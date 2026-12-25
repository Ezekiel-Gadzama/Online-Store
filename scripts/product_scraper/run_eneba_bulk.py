"""Deprecated — use: python run_harvest.py --source eneba"""
from run_harvest import main

if __name__ == "__main__":
    import sys

    if "--source" not in sys.argv:
        sys.argv[1:1] = ["--source", "eneba"]
    main()