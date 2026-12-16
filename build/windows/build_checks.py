"""Validações de artefatos usadas pelo build Windows.

Este módulo é executado pelo ``build.ps1`` e também pode ser testado em Linux,
sem gerar executável ou instalador.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


class BuildValidationError(RuntimeError):
    """Falha de validação do resultado do build."""


def validate_artifacts(
    exe: Path,
    installer: Path | None = None,
    *,
    installer_required: bool,
    min_exe_bytes: int = 5_000_000,
    min_installer_bytes: int = 5_000_000,
) -> dict[str, object]:
    """Confirma que os artefatos esperados existem e têm tamanho plausível."""
    errors: list[str] = []

    if not exe.is_file():
        errors.append(f"executável não encontrado: {exe}")
    elif exe.stat().st_size < min_exe_bytes:
        errors.append(
            f"executável muito pequeno ({exe.stat().st_size} bytes): {exe}"
        )

    installer_exists = bool(installer and installer.is_file())
    if installer_required:
        if not installer_exists:
            errors.append(f"instalador não encontrado: {installer}")
        elif installer.stat().st_size < min_installer_bytes:
            errors.append(
                f"instalador muito pequeno ({installer.stat().st_size} bytes): "
                f"{installer}"
            )

    if errors:
        raise BuildValidationError("; ".join(errors))

    return {
        "exe": str(exe),
        "exe_bytes": exe.stat().st_size,
        "installer": str(installer) if installer_exists else None,
        "installer_bytes": installer.stat().st_size if installer_exists else None,
        "installer_generated": bool(installer_exists and installer_required),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Valida os artefatos gerados pelo build Windows."
    )
    parser.add_argument("--exe", type=Path, required=True)
    parser.add_argument("--installer", type=Path)
    parser.add_argument(
        "--skip-installer",
        action="store_true",
        help="valida somente o executável",
    )
    parser.add_argument("--json", action="store_true", help="saída em JSON")
    parser.add_argument("--min-exe-bytes", type=int, default=5_000_000)
    parser.add_argument("--min-installer-bytes", type=int, default=5_000_000)
    args = parser.parse_args(argv)

    try:
        result = validate_artifacts(
            args.exe,
            args.installer,
            installer_required=not args.skip_installer,
            min_exe_bytes=args.min_exe_bytes,
            min_installer_bytes=args.min_installer_bytes,
        )
    except BuildValidationError as exc:
        print(f"[ERRO] {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(result, ensure_ascii=False))
    else:
        print(f"Executável validado: {result['exe']}")
        if result["installer_generated"]:
            print(f"Instalador validado: {result['installer']}")
        else:
            print("Instalador não exigido neste build.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
