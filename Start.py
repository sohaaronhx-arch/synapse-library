"""Double-click with Python 3.10+ or run python -B Start.py from a clean source tree."""
import sys
if __name__=='__main__':
    if sys.version_info<(3,10):
        raise SystemExit('Python 3.10+ required')
    sys.dont_write_bytecode=True
    from synext.desk import main
    main()
