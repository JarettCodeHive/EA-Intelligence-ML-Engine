# Monte Carlo Customer-Count Sensitivity

## Purpose

Monte Carlo simulation represents uncertainty around the customer-count assumption when historical evidence or a validated predictive model is unavailable.

It does not require model training and does not discover the correct growth percentage. It repeatedly samples from the approved assumption distribution and shows the resulting range of possible customer counts.

## Approved POC profile

The configuration is stored in `config/simulations.json` and linked to the existing customer-count assumption profile.

```text
Distribution: triangular
Minimum customer change: -5%
Most likely customer change: +5%
Maximum customer change: +10%
Iterations: 10,000
Random seed: 42
```

The fixed random seed makes repeated runs reproducible.

## Flow

```mermaid
flowchart LR
    A[Observed customer count] --> D[Monte Carlo engine]
    B[Approved assumption distribution] --> D
    C[Iterations and random seed] --> D
    D --> E[10,000 simulated customer counts]
    E --> F[P10, P50, mean and P90]
    E --> G[Probability above baseline]
    E --> H[Distribution histogram]
```

For each iteration:

```text
Simulated customers = baseline customers × (1 + sampled percentage / 100)
```

## Example using 7,931 baseline customers

With the current profile and seed, the simulation produces approximately:

| Measure | Customer count |
|---|---:|
| P10 | 7,843.15 |
| P50 | 8,221.74 |
| Mean | 8,195.91 |
| P90 | 8,504.22 |
| Probability above 7,931 | 83.16% |

These values describe the configured assumption distribution. They do not establish that the customer count will actually increase.

## Runtime behavior

The simulation runs automatically when:

- The Agent selects the Growth contract-duration capability.
- No explicit customer-count percentage is provided.
- The approved registry-default assumption profile is enabled.

An explicit command-line assumption overrides the default profile and does not use the default Monte Carlo distribution.

The fallback and simulation can be disabled with:

```bash
python scripts/run_what_if.py --no-default-assumptions
```

## Outputs

The simulation is included in:

- JSON output.
- Self-contained HTML report.
- Streamlit UI.
- Locked result supplied to the explanation Agent.

The HTML and UI show P10, P50, mean, P90, probability above baseline, iteration count, seed, evidence classification and a histogram.

## Evidence classification

All current simulation outputs are classified as:

```text
assumption_based
```

They are also marked:

```text
historically_validated: false
production_ratification_required: true
```

If the distribution is later calibrated from pilot or historical evidence, the profile and evidence classification must be reviewed and versioned rather than silently overwritten.
