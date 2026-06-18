import os
import shutil
from pathlib import Path


def confirm_no_scraping_errors(log_dir: str = "./error_logs") -> bool:
    """
    Confirm that the error_logs directory does not exist or is empty.

    Args:
        log_dir (str): The path to the directory to check.

    Returns:
        bool: True if the directory does not exist or is empty, False otherwise.
    """
    if not os.path.exists(log_dir):
        print("No scraping errors: The log directory does not exist.")
        return True

    if not os.listdir(log_dir):
        print("No scraping errors: The log directory is empty.")
        return True

    print("Scraping errors exist: The log directory is not empty.")
    return False


def setup_working_directory(raw_data_dir: Path, working_directory: Path):
    """
    Prepares the working environment for data processing.

    This function:

    1. Checks for any scraping errors that might affect data integrity

    2. Creates the derived data directory if it doesn't exist

    3. Removes any existing working directory to ensure a clean state

    4. Copies the raw data directory to the working directory

    Raises:
        Exception: If scraping errors are detected in the error_logs directory

    Returns:
        None
    """
    if not confirm_no_scraping_errors():
        raise Exception(
            "Processing halted: Scraping errors were detected in the error_logs directory. Please check the logs and resolve the issues before continuing."
        )
    os.makedirs("./data/derived", exist_ok=True)
    # Get the files
    # Copy RAW directory to WORKING directory recursively
    if os.path.exists(working_directory):
        shutil.rmtree(working_directory)  # Remove if exists to ensure clean copy
    shutil.copytree(raw_data_dir, working_directory)
