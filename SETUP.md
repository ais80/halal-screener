# SABR World Economic View Tool - Setup Guide

## 1. Install Python Dependencies

```bash
# Windows
cd "G:/Documents/Investing and Zacks/Sabr Wealth/Tool"
pip install -r requirements.txt

# Linux
cd ~/Documents/Sabr\ Wealth/Sabr\ Wealth/Tool
pip3 install -r requirements.txt
# If tkinter is missing: sudo apt install python3-tk  (Debian/Ubuntu)
```

## 2. Get a Free FRED API Key

1. Go to https://fred.stlouisfed.org/
2. Click **"My Account"** (top right) and create a free account
3. After logging in, go to **My Account -> API Keys**
4. Click **"Request API Key"**
5. Fill in the form (application description can be anything, e.g. "Personal economic research")
6. Copy the API key

## 3. Set the API Key

**Option A - Edit config.py directly:**
Open `Tool/config.py` and replace `YOUR_FRED_API_KEY_HERE` with your key:
```python
FRED_API_KEY = "your_actual_key_here"
```

**Option B - Set as environment variable:**
```bash
# Windows (PowerShell)
$env:FRED_API_KEY = "your_actual_key_here"

# Windows (CMD)
set FRED_API_KEY=your_actual_key_here

# Linux/Mac
export FRED_API_KEY="your_actual_key_here"
```

## 4. Run the Tools

**World Economic View:**
```bash
# Windows
python run.py
python run.py --offline

# Linux
python3 run.py
# or use the launcher:
./run.sh
./run.sh --offline
```

**WISS Analyzer (GUI):**
```bash
# Windows: double-click "WISS Analyzer.bat"
# Linux:   double-click "wiss_analyzer.sh" or run:
./wiss_analyzer.sh
```

**Halal Screener:**
```bash
# Windows: double-click "Halal Screener.bat"
# Linux:   double-click "halal_screener.sh" or run:
./halal_screener.sh AAPL MSFT
```

## 5. Outputs

- **`World Economic View.xlsx`** - Full workbook with all indicators, formatted sheets
- **`dashboard.html`** - Open in any browser for interactive charts and traffic lights
- **`cache/`** folder - Raw data CSVs for offline re-runs

## 6. Monthly Workflow

1. Run `python run.py` on the 1st business day of each month
2. Open `dashboard.html` for a quick overview
3. Open `World Economic View.xlsx` for detailed analysis
4. Manually update ISM Industry Rankings (see "ISM Instructions" sheet in the workbook)
5. Add your qualitative commentary to the GDP View sheet
