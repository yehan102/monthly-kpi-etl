from pathlib import Path
import os

from prepare.utils import get_files


def unzip_files(dir: Path):
    """
    Extracts all zip files in the working directory and removes the original archives.

    This function finds all zip files matching the patterns 'INV', 'GAP', and 'TSR' in
    the working directory, decompresses them, and then deletes the original zip files
    to save space. Extracted files will maintain their directory structure.

    Raises:
        Exception: If there are errors during decompression or file deletion

    Returns:
        None
    """
    files = [
        file
        for ptn in ["INV", "GAP", "TSR", "KPI"]
        for file in get_files(dir, pattern=f".{ptn}.", ext="zip")
    ]

    # Unzip each file in the working directory
    for file in files:
        print(f"Decompressing {file}...")
        extracted_dir = decompress_zip(str(file))
        print(f"Files extracted to {extracted_dir}")
        # Delete the zip file after decompression
        try:
            os.remove(file)
            print(f"Deleted zip file: {file}")
        except Exception as e:
            print(f"Error deleting zip file {file}: {e}")


def decompress_zip(file_path: str, extract_to: str | None = None) -> str:
    """
    Decompress the specified zip file into a directory.

    Args:
        file_path (str): The path to the zip file to decompress.
        extract_to (str, optional): The directory to extract files to.
                                    Defaults to the same directory as the zip file.

    Returns:
        str: The path to the directory where files were extracted.
    """
    import zipfile

    # Set the extraction directory
    if extract_to is None:
        extract_to = os.path.splitext(file_path)[
            0
        ]  # Remove .zip extension for directory name

    # Ensure the directory exists
    os.makedirs(extract_to, exist_ok=True)

    # Extract all the contents of the zip file
    with zipfile.ZipFile(file_path, "r") as zipf:
        zipf.extractall(extract_to)

    return extract_to


def compress_directory(directory: str) -> str:
    """
    Compress the specified directory into a zip file.

    Args:
        directory (str): The path of the directory to compress.

    Returns:
        str: The path to the created zip file.
    """
    import zipfile

    # Get the absolute path of the directory
    dir_path = os.path.abspath(directory)
    # Create a zip file with the same name as the directory
    zip_file_path = dir_path + ".zip"

    # Compress the directory
    with zipfile.ZipFile(zip_file_path, "w", zipfile.ZIP_DEFLATED) as zipf:
        for root, _, files in os.walk(dir_path):
            for file in files:
                file_path = os.path.join(root, file)
                # Add the file to the zip file, using a relative path
                zipf.write(file_path, os.path.relpath(file_path, start=dir_path))

        return zip_file_path
