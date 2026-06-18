import os
from contextlib import contextmanager


@contextmanager
def change_directory(new_path):
    original_path = os.getcwd()  # Save the current working directory
    try:
        os.chdir(new_path)  # Change to the new directory
        yield  # Control is passed to the code block inside the 'with' statement
    finally:
        os.chdir(original_path)  # Revert back to the original directory


# Usage example
if __name__ == "__main__":
    print("Original Directory:", os.getcwd())

    with change_directory("/tmp/"):
        print("Inside With Block:", os.getcwd())
        # Perform file operations in the new directory here

    print("Back to Original Directory:", os.getcwd())
