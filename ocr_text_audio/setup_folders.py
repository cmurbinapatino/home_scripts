import json
from pathlib import Path


def load_or_create_config(config_path: str = None) -> Path:
    """
    Lee config.json y devuelve la carpeta base como Path.
    """
    # Si no se proporciona ruta, busca en la carpeta del script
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

    # Lee el JSON.
    try:
        with config_file.open("r", encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        raise ValueError(f"config.json tiene formato JSON inválido: {e}")

    # Valida directory.
    directory = data.get("directory")
    if not directory:
        raise ValueError("El campo 'directory' es obligatorio en config.json")

    base_path = Path(directory)

    # Si la carpeta base no existe, la crea.
    if not base_path.exists():
        base_path.mkdir(parents=True, exist_ok=True)
        print(f"[OK] Carpeta base creada: {base_path}")

    if not base_path.is_dir():
        raise ValueError(f"La ruta indicada no es una carpeta válida: {base_path}")

    print(f"[OK] config.json cargado: {config_file}")
    return base_path


def create_transcription_structure(base_path: Path) -> None:
    """
    Crea la estructura de carpetas del proyecto si aún no existe.

    Nueva estructura:
    - input/audio
    - input/images
    - input/video
    - output/audio_txt
    - output/image_txt
    - logs
    - processed/audio
    - processed/images
    - processed/video
    """
    root = base_path / "transcriptions"

    folders = [
        root,

        # Entrada
        root / "input",
        root / "input" / "audio",
        root / "input" / "images",
        root / "input" / "video",

        # Salida
        root / "output",
        root / "output" / "audio_txt",
        root / "output" / "image_txt",

        # Logs
        root / "logs",

        # Procesados
        root / "processed",
        root / "processed" / "audio",
        root / "processed" / "images",
        root / "processed" / "video",
    ]

    for folder in folders:
        try:
            folder.mkdir(parents=True, exist_ok=True)
            print(f"[OK] Carpeta lista: {folder}")
        except Exception as e:
            print(f"[ERROR] No se pudo crear {folder}: {e}")
            raise


def main() -> None:
    """
    Punto de entrada del script.
    """
    try:
        base_path = load_or_create_config()
        create_transcription_structure(base_path)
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