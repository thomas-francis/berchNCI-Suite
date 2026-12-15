# BerchNCI Suite

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![Flask 3.0](https://img.shields.io/badge/Flask-3.0.2-green.svg)](https://flask.palletsprojects.com/)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.XXXXXXX.svg)](https://doi.org/10.5281/zenodo.XXXXXXX)

**BerchNCI Suite** is an open-source, web-based computational chemistry platform for parsing, analyzing, and tabulating non-covalent interactions (NCIs) from **Gaussian**, **ORCA**, and **Multiwfn** output files. Developed at the **Centre for Theoretical and Computational Chemistry (CTCC)**, it automates publication-ready Excel reporting (Times New Roman 12 pt, 20 pt row height, explicit borders) and high-resolution 3D molecular visualization.

**Live Web Portal:** [https://berchnci.thertlab.org](https://berchnci.thertlab.org)

---

## Modules Overview

| Module | Input Formats | Processing Mode | Key Outputs |
| :--- | :--- | :--- | :--- |
| **Interaction Energy** | Gaussian `.log`/`.out`, ORCA `.out` | Client-side | BSSE-corrected & raw interaction energies (`.xlsx`) |
| **LED Parser** | ORCA DLPNO-CCSD(T) `.out` | Client-side | Local Energy Decomposition breakdown (`.xlsx`) |
| **QTAIM Properties** | Multiwfn `CPprop.txt` | Client-side | Electron density ($\rho$), Laplacian ($\nabla^2\rho$), $V(r)$, $G(r)$, $H(r)$ (`.xlsx`) |
| **NBO $E^{(2)}$ Extractor** | Gaussian NBO `.log`/`.out` | Client-side | Filtered top-$N$ donor–acceptor $E^{(2)}$ interactions (excluding `RY*`), multi-sheet `.xlsx` |
| **Structural & Vibrational** | Gaussian `.log`/`.out` | Client-side | Bond lengths, bond angles, stretching frequencies with optional scaling, 3D previews (`.xlsx`) |
| **CVB Index Calculator** | Wavefunction (`.wfn`/`.wfx`/`.fchk`) | Server-side (Multiwfn) | Core–Valence Bifurcation (CVB) indices for hydrogen bonding (`.xlsx`) |
| **3D Molecule Exporter** | Gaussian/ORCA `.log`/`.out`, `.xyz`, PubChem Name | Client-side | Labeled 3D renders (TIFF, PNG, JPEG, WebP up to 3000×2250), PubChem properties (`.xlsx`) |

> **Client-Side Privacy & Speed:** Six of the seven modules execute locally inside the user's browser using JavaScript (`ExcelJS`, `xlsx-js-style`, `3Dmol.js`, `UTIF.js`, `JSZip`), so quantum chemical log files stay on the user's device. Only the **CVB Index Calculator** invokes a server-side Multiwfn binary.

---

## Repository Structure

```text
BerchNCI-Suite/
├── app.py                  # Flask application entry point and routes
├── modules/
│   ├── __init__.py
│   └── cvb.py              # Server-side Multiwfn wrapper for CVB index calculation
├── templates/              # Jinja2 HTML templates (client-side parsers & 3D viewers)
├── static/                 # CSS, icons, and static assets
├── samples/                # Benchmark test files for verification
│   ├── gaussian/           # Monomer, dimer, and NBO .log files
│   ├── orca/               # DLPNO-CCSD(T) LED .out files
│   └── multiwfn/           # QTAIM CPprop.txt and wavefunction samples
├── requirements.txt        # Pinned Python dependencies
├── LICENSE                 # Open-source license
└── README.md               # Documentation and deployment guide
