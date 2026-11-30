#!/usr/bin/env python3
"""Validate all registries, references, and formula expressions offline."""

import json

from ea_generalized_whatif.calculation import FormulaEngine
from ea_generalized_whatif.config import RuntimeSettings
from ea_generalized_whatif.registry import RegistryStore


def main() -> None:
    settings = RuntimeSettings.from_env(require_user=False)
    registries = RegistryStore(settings.registry_dir)
    FormulaEngine(registries)
    print(
        json.dumps(
            {
                "status": "valid",
                "registry_directory": str(settings.registry_dir),
                "fingerprint": registries.fingerprint,
                "counts": {
                    name: len(registries.all(name))
                    for name in (
                        "metrics",
                        "levers",
                        "filters",
                        "formulas",
                        "capabilities",
                        "queries",
                        "assumptions",
                        "simulations",
                    )
                },
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
