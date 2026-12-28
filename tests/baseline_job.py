"""Job file: tells pyATS which test scripts to run."""
from pathlib import Path

from pyats.easypy import run


def main(runtime):
    run(testscript=str(Path(__file__).with_name("baseline.py")), runtime=runtime)
