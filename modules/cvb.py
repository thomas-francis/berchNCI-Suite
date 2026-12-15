import base64
import contextlib
import fcntl
import io
import os
import re
import subprocess
import tempfile
import xlsxwriter

LOCK_FILE = "/tmp/ctcc_multiwfn.lock"
ATOMS_PATTERN = re.compile(r"^\d+\s*,\s*\d+\s*,\s*\d+$")

ELF_CV_D_REGEX = re.compile(
    r"ELF\(C-V,\s*D\)\s*[:=]\s*([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)",
    re.IGNORECASE,
)
ELF_CV_A_REGEX = re.compile(
    r"ELF\(C-V,\s*A\)\s*[:=]\s*([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)",
    re.IGNORECASE,
)
ELF_DHA_REGEX = re.compile(
    r"ELF\(DH-A\)\s*[:=]\s*([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)",
    re.IGNORECASE,
)
CVB_REGEX = re.compile(
    r"(?:The\s+CVB\s+index,\s*namely\s+ELF\(C-V,\s*D\)\s*-\s*ELF\(DH-A\)|Core-Valence\s+Bifurcation\s*\(CVB\)\s*index|CVB\s*index)\s*[:=]\s*([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)",
    re.IGNORECASE,
)


@contextlib.contextmanager
def multiwfn_lock():
    """Serialize Multiwfn execution across Gunicorn workers to prevent OOM on 1 GB RAM."""
    with open(LOCK_FILE, "w") as lock_fp:
        fcntl.flock(lock_fp, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_fp, fcntl.LOCK_UN)


def resolve_multiwfn_binary():
    """Locate the Multiwfn executable via environment variable or local project directory."""
    env_path = os.environ.get("MULTIWFN_PATH")
    if env_path and os.path.isfile(env_path):
        return env_path

    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    candidates = [
        os.path.join(base_dir, "Multiwfn", "Multiwfn"),
        os.path.join(base_dir, "Multiwfn_3.8_dev_bin_Linux_noGUI", "Multiwfn"),
        os.path.join(base_dir, "Multiwfn"),
    ]
    for path in candidates:
        if os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return None


def stream_file_to_disk(uploaded_file, dest_path, chunk_size=65536):
    """Write uploaded .wfn/.wfx file to disk in 64 KB chunks to keep RAM flat."""
    with open(dest_path, "wb") as out_f:
        while True:
            chunk = uploaded_file.stream.read(chunk_size)
            if not chunk:
                break
            out_f.write(chunk)


def _extract_float(pattern, text):
    match = pattern.search(text)
    if not match:
        return None
    try:
        return float(match.group(1))
    except ValueError:
        return None


def parse_cvb_metrics(stdout_text):
    """Extract ELF components and CVB index directly from Multiwfn stdout."""
    elf_cv_d = _extract_float(ELF_CV_D_REGEX, stdout_text)
    elf_cv_a = _extract_float(ELF_CV_A_REGEX, stdout_text)
    elf_dha = _extract_float(ELF_DHA_REGEX, stdout_text)
    cvb_val = _extract_float(CVB_REGEX, stdout_text)

    if cvb_val is None and elf_cv_d is None and elf_cv_a is None and elf_dha is None:
        return None

    return {
        "ELF(C-V,D)": elf_cv_d,
        "ELF(C-V,A)": elf_cv_a,
        "ELF(DH-A)": elf_dha,
        "CVB index": cvb_val,
    }


def build_cvb_excel_b64(table_data):
    """Generate a styled Times New Roman 12pt Excel workbook (row height 20) and return base64."""
    output = io.BytesIO()
    workbook = xlsxwriter.Workbook(output, {"in_memory": True})
    ws = workbook.add_worksheet("CVB Index")

    header_fmt = workbook.add_format({
        "font_name": "Times New Roman",
        "font_size": 12,
        "bold": True,
        "align": "center",
        "valign": "vcenter",
        "border": 1,
    })
    text_fmt = workbook.add_format({
        "font_name": "Times New Roman",
        "font_size": 12,
        "align": "left",
        "valign": "vcenter",
        "border": 1,
    })
    num_fmt = workbook.add_format({
        "font_name": "Times New Roman",
        "font_size": 12,
        "align": "center",
        "valign": "vcenter",
        "border": 1,
        "num_format": "0.0000",
    })
    na_fmt = workbook.add_format({
        "font_name": "Times New Roman",
        "font_size": 12,
        "align": "center",
        "valign": "vcenter",
        "border": 1,
    })

    headers = ["System", "ELF(C-V,D)", "ELF(C-V,A)", "ELF(DH-A)", "CVB index"]
    widths = [26, 16, 16, 16, 16]
    ws.set_row(0, 20)
    for col_idx, (title, width) in enumerate(zip(headers, widths)):
        ws.set_column(col_idx, col_idx, width)
        ws.write(0, col_idx, title, header_fmt)

    for row_idx, item in enumerate(table_data, start=1):
        ws.set_row(row_idx, 20)
        ws.write(row_idx, 0, item["System"], text_fmt)
        for col_offset, key in enumerate(["ELF(C-V,D)", "ELF(C-V,A)", "ELF(DH-A)", "CVB index"], start=1):
            val = item.get(key)
            if val is not None:
                ws.write_number(row_idx, col_offset, val, num_fmt)
            else:
                ws.write(row_idx, col_offset, "N/A", na_fmt)

    workbook.close()
    output.seek(0)
    return base64.b64encode(output.read()).decode("utf-8")


def run_cvb_logic(request):
    """Process uploaded .wfn/.wfx files via Multiwfn and return a dict matching cvb.html."""
    files = request.files.getlist("w_file[]")
    atoms_list = request.form.getlist("w_atoms[]")

    table_data = []
    warnings = []

    if not files or not any(f and f.filename for f in files):
        warnings.append("Please upload at least one .wfn or .wfx file.")
        return {"table_data": table_data, "excel_b64": None, "image_b64": None, "warnings": warnings}

    multiwfn_bin = resolve_multiwfn_binary()
    if not multiwfn_bin:
        warnings.append("Multiwfn executable was not found on the server. Check MULTIWFN_PATH.")
        return {"table_data": table_data, "excel_b64": None, "image_b64": None, "warnings": warnings}

    run_env = os.environ.copy()
    run_env["OMP_NUM_THREADS"] = "1"
    run_env["MKL_NUM_THREADS"] = "1"
    multiwfn_dir = os.path.dirname(multiwfn_bin)

    for idx, uploaded_file in enumerate(files):
        if not uploaded_file or not uploaded_file.filename:
            continue

        filename = os.path.basename(uploaded_file.filename)
        system_name = os.path.splitext(filename)[0]
        raw_atoms = atoms_list[idx].strip() if idx < len(atoms_list) else ""

        if not ATOMS_PATTERN.match(raw_atoms):
            warnings.append(
                f"Skipped '{filename}': invalid atom indices '{raw_atoms}'. "
                "Enter three comma-separated integers (Donor, Hydrogen, Acceptor, e.g., 1, 3, 4)."
            )
            continue

        normalized_atoms = ",".join(part.strip() for part in raw_atoms.split(","))
        command_sequence = f"200\n1\n{normalized_atoms}\n0\nq\n"

        with tempfile.TemporaryDirectory(prefix="ctcc_cvb_") as tmpdir:
            ext = os.path.splitext(filename)[1].lower() or ".wfn"
            safe_input_path = os.path.join(tmpdir, f"input{ext}")
            stream_file_to_disk(uploaded_file, safe_input_path)

            settings_src = os.path.join(multiwfn_dir, "settings.ini")
            settings_dst = os.path.join(tmpdir, "settings.ini")
            if os.path.isfile(settings_src) and not os.path.exists(settings_dst):
                try:
                    os.symlink(settings_src, settings_dst)
                except OSError:
                    pass

            try:
                with multiwfn_lock():
                    proc = subprocess.run(
                        [multiwfn_bin, safe_input_path],
                        input=command_sequence,
                        text=True,
                        capture_output=True,
                        cwd=tmpdir,
                        env=run_env,
                        timeout=120,
                        check=True,
                    )
            except subprocess.TimeoutExpired:
                warnings.append(f"'{filename}' timed out after 120 seconds in Multiwfn.")
                continue
            except subprocess.CalledProcessError as exc:
                warnings.append(f"Multiwfn exited with code {exc.returncode} while processing '{filename}'.")
                continue
            except OSError as exc:
                warnings.append(f"Failed to launch Multiwfn for '{filename}': {exc}")
                continue

            metrics = parse_cvb_metrics(proc.stdout)
            if metrics is None:
                warnings.append(
                    f"No CVB/ELF output found in Multiwfn stdout for '{filename}' (atoms: {normalized_atoms})."
                )
                continue

            row = {"System": system_name}
            for k, v in metrics.items():
                row[k] = round(v, 4) if v is not None else None
            table_data.append(row)

    if not table_data:
        warnings.append("No CVB data could be extracted. Verify your wavefunction file and atom indices.")
        return {"table_data": [], "excel_b64": None, "image_b64": None, "warnings": warnings}

    excel_b64 = build_cvb_excel_b64(table_data)
    return {
        "table_data": table_data,
        "excel_b64": excel_b64,
        "image_b64": None,
        "warnings": warnings,
    }