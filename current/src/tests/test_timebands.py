import pandas as pd
from ..core.helperfunctions import assign_time_band
import pytest

def test_assign_time_band_summer_winter_boundary():
    # Create a DataFrame that spans the summer/winter boundary
    idx = pd.date_range(
        "2025-03-31 00:00", "2025-04-01 23:30",
        freq="30min", tz="Australia/Melbourne"
    )
    df = pd.DataFrame(index=idx)

    out = assign_time_band(df)

    # 16:00 should be Shoulder (Winter weekday: 10am–5pm)
    assert out.loc["2025-03-31 16:00", "time_band"] == "Shoulder", "March 31 16:00 should be Shoulder (winter)"
    
    # 10:00 should be Shoulder (Winter weekday: 10am–5pm)
    assert out.loc["2025-03-31 10:00", "time_band"] == "Shoulder", "March 31 10:00 should be Shoulder (winter)"

    # 14:00 should be Off-Peak (Winter weekday: Off-Peak all other times)
    assert out.loc["2025-04-01 08:00", "time_band"] == "Peak", "April 1 08:00 should be Peak (winter)"
    assert out.loc["2025-04-01 14:00", "time_band"] == "Shoulder", "April 1 14:00 should be Shoulder (winter)"
    assert out.loc["2025-04-01 23:30", "time_band"] == "Off-Peak", "April 1 23:30 should be Off-Peak"



    
