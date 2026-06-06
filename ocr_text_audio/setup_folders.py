"""Create the configured folder structure used by the OCR/audio pipeline."""

import json
from pathlib import Path

from batch_processor import ensure_structure


def load_or_create_config(config_path: str = None) -> dict:
    """
    Lee config.json y devuelve el diccionario completo de configuración.
    """
    if config_path is None:
        script_dir = Path(__file__).resolve().parent
        config_file = script_dir / "config.json"
    else:
        config_file = Path(config_path)

    if not config_file.exists():
        raise FileNotFoundError(
            f"No existe config.json en: {config_file}\n"
            "Por favor, crea el archivo config.json con la configuración necesaria."
        )

    try:
        with config_file.open("r", encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        raise ValueError(f"config.json tiene formato JSON inválido: {e}")

    if not data.get("directory"):
        raise ValueError("El campo 'directory' es obligatorio en config.json")

    print(f"[OK] config.json cargado: {config_file}")
    return data


def create_transcription_structure(base_path: Path, config: dict | None = None) -> None:
    """
    Crea la estructura de carpetas leyendo las rutas desde config["folders"].
    """
    paths = ensure_structure(base_path, config)
    for folder in paths.values():
        print(f"[OK] Carpeta lista: {folder}")


def main() -> None:
    """
    Punto de entrada del script.
    """
    try:
        config = load_or_create_config()
        base_path = Path(config["directory"])

        if not base_path.exists():
            base_path.mkdir(parents=True, exist_ok=True)
            print(f"[OK] Carpeta base creada: {base_path}")

        if not base_path.is_dir():
            raise ValueError(f"La ruta indicada no es una carpeta válida: {base_path}")

        create_transcription_structure(base_path, config)
        print("\nProceso completado correctamente.")

    except FileNotFoundError as exc:
        print(f"[ERROR] {exc}")

    except ValueError as exc:
        print(f"[ERROR] {exc}")

    except json.JSONDecodeError as exc:
        print(f"[ERROR] JSON inválido en config.json: {exc}")

    except Exception as exc:
        import traceback
        print(f"[ERROR] {exc}")
        print("\nTraceback completo:")
        traceback.print_exc()


if __name__ == "__main__":
    main()
