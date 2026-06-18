from pathlib import Path
import os


def get_files(
    dir: Path, pattern: str | None = None, ext: str | None = None
) -> list[Path]:
    """
    Retrieve a list of file paths with the specified extension and/or containing a specific pattern.

    Args:
        ext (str, optional): The file extension to look for, without the leading dot.
                             For example, use "zip" for ".zip" files. Defaults to None.
        pattern (str, optional): A pattern that the filename should contain. Defaults to None.

    Returns:
        list[str]: A list of paths to files that match the given extension and/or pattern.
    """
    files = [
        [
            os.path.join(root, file)
            for file in files
            if (ext is None or file.endswith("." + ext))
            and (pattern is None or pattern in file)
        ]
        for root, _, files in os.walk(dir)
    ]
    # Flatten the list
    files = [Path(file) for sublist in files for file in sublist]
    return files


def get_csv_name(excel_path: Path) -> Path:
    csv_name = os.path.splitext(excel_path)[0] + ".csv"
    return Path(csv_name)
