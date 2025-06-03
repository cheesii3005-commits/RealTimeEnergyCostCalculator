# Energy Cost Calculator API Usage Guide

## Overview
The Energy Cost Calculator consists of two main components:
1. **API Server**: Provides access to customer data, tariff information, and meter readings
2. **Calculation System**: Performs the actual energy cost calculations

## API Server Setup

1. Install dependencies:
```bash
pip install fastapi uvicorn sqlalchemy pydantic requests
```

2. Start the API server:
```bash
uvicorn api.main:app --reload
```

The API will be available at `http://localhost:8000`


## API Endpoints

### Calculate Energy Costs
`POST /calculate/`

Calculates energy costs for a customer over a specified period.

**Request Body:**
```json
{
    "customer_id": 1,
    "start_date": "2024-01-01",
    "end_date": "2024-01-31"
}
```

**Response:**
```json
{
    "region": {
        "id": 1,
        "region_name": "Example Region",
        "loss_factor": 1.1,
        "retail_peak_start": 8,
        "retail_peak_end": 22,
        "summer_months": [12, 1, 2]
    },
    "tariff_components": [
        {
            "name": "Peak Energy",
            "rate": 0.15,
            "unit": "kWh",
            "charge_type": "energy",
            "loss_factor": null,
            "conditions": {
                "peak_hours": {
                    "start": 8,
                    "end": 22
                }
            }
        }
    ],
    "meter_readings": [
        {
            "timestamp": "2024-01-01T00:00:00",
            "kwh_consumed": 100.0,
            "kva": 50.0
        }
    ]
}
```

## Running the System

The system can be run in two ways: using the API or using local files.

### Using the API (Recommended)

1. Make sure the API server is running:
```bash
uvicorn api.main:app --reload
```

2. Run the system with API data:
```bash
python system.py --start 2024-01-01 --end 2024-01-31 --api --customer-id 1
```

Optional API arguments:
- `--api-url`: Specify a different API URL (defaults to http://localhost:8000)
```bash
python system.py --start 2024-01-01 --end 2024-01-31 --api --customer-id 1 --api-url http://other-server:8000
```

### Using Local Files (Legacy)

1. Prepare your data files:
   - Meter readings file (CSV/Excel)
   - Tariff plan configuration

2. Run the system with local files:
```bash
python system.py --start 2024-01-01 --end 2024-01-31 --data path/to/data.csv --plan plan_name
```

### Command Line Arguments

Required arguments:
- `--start`: Start date in YYYY-MM-DD format
- `--end`: End date in YYYY-MM-DD format

For API mode:
- `--api`: Flag to use API mode
- `--customer-id`: Customer ID to calculate for

For file mode:
- `--data`: Path to meter data file
- `--plan`: Tariff plan name

Optional arguments:
- `--api-url`: API server URL (default: http://localhost:8000)


## Error Handling
The system handles various error cases:
- Invalid customer ID
- Missing meter readings
- Invalid date ranges
- API connection issues

Example with error handling:
```python
try:
    invoice = billing.calculate_from_api(
        api_url="http://localhost:8000",
        customer_id=1,
        start_date=date(2024, 1, 1),
        end_date=date(2024, 1, 31)
    )
    print(f"Total: ${invoice.total_amount:.2f}")
except requests.RequestException as e:
    print(f"API Error: {e}")
except ValueError as e:
    print(f"Calculation Error: {e}")
```

## Data Requirements

The API expects the following data to be present in the database:
1. Customer information
2. Region details with peak hours and loss factors
3. Tariff components with rates and conditions
4. Meter readings with kWh consumption and kVA values

## Common Issues

1. **API Connection Failed**
   - Check if the API server is running
   - Verify the API URL is correct
   - Check network connectivity

2. **Invalid Customer ID**
   - Ensure the customer exists in the database
   - Verify the customer has associated meter readings

3. **No Data for Period**
   - Check if meter readings exist for the specified date range
   - Verify the date format is correct (YYYY-MM-DD)
