from importlib import import_module
import sys
# adjust path if needed so package imports work; run from repo root
sys.path.insert(0, '.')

try:
    m = import_module('core.database')
    # try common attribute names
    engine = getattr(m, 'engine', None)
    if engine is not None:
        print("engine.url:", getattr(engine, 'url', 'N/A'))
    else:
        # some projects return engine via get_engine()
        get_engine = getattr(m, 'get_engine', None)
        if get_engine:
            e = get_engine()
            print("get_engine() ->", getattr(e, 'url', 'N/A'))
        else:
            print("No engine attribute found in core.database; open the file to inspect defaults.")
except Exception as e:
    print("Failed to import core.database:", e)
