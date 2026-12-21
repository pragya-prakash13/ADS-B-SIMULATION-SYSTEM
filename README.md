# ADS-B Aircraft Monitoring & RF Simulation

An academic Python engineering portfolio project exploring aircraft state-vector monitoring, communication-channel modelling and anomaly flagging. The live monitoring and offline simulation components are distinct; neither is an operational air-traffic safety system.

## What is implemented

- Offline RF simulation: PPM waveform modelling, BER versus SNR, Doppler analysis, and link-budget/coverage plots.
- Aircraft traffic and density simulation, congestion analysis and visualization.
- Separate regional aircraft-data monitoring scripts for India, the Middle East and the USA.
- Rule-based anomaly analysis for inconsistent aircraft state updates. A flag is not confirmation of spoofing or malicious activity.

## Repository layout

| Path | Purpose |
|---|---|
| `main.py` | Runs the offline engineering simulation |
| `layer1_rf/` | RF, channel and BER modelling |
| `layer2_coverage/` | Link budget and coverage estimates |
| `layer3_security/` | Offline security analysis |
| `layer4_analytics/` | Traffic simulation and analytics |
| `dashboard/` | Plot generation and visualization |
| `decoder/` | ADS-B decoding components |
| `live_india.py`, `live_middleeast.py`, `live_america.py` | Regional monitoring entry points |

## Getting started

From the project root, create a Python virtual environment, activate it and install the requirements:

```bash
python -m venv .venv
# Activate .venv for your operating system.
python -m pip install -r requirements.txt
python main.py
```

This command is intended for the offline simulation. A graphical Matplotlib backend may be required for interactive figures. The regional live scripts depend on external data availability, service limits and configuration; inspect their settings before running them.

## Example outputs

![RF and traffic simulation dashboard](adsb_dashboard.png)

![Offline anomaly analysis dashboard](adsb_security_dashboard.png)

The committed screenshots are illustrative outputs, not current live airspace information.

## Validation and limitations

- Compare simulated BER with the analytical reference on the same SNR scale; record random seeds, sample counts and assumptions.
- Treat link-budget and coverage outputs as model estimates, not measured receiver coverage.
- Validate rule-based flags against explicitly labelled offline scenarios; report false positives and false negatives.
- Do not describe API-derived inconsistencies as confirmed attacks. This project is for offline simulation and monitoring; it does not transmit radio signals.
- Reproduce results in a clean environment before quoting performance numbers. The setup commands and screenshots have been reviewed against the repository structure; this documentation change does not certify runtime execution.

## Next improvements

Add a minimal reproducible sample dataset, automated tests for BER and anomaly rules, pinned dependencies, structured configuration, a short demo video and a results table with dated run conditions.
