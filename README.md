# CSCE4350 Auto Parts Project

Retail auto-parts application using React, Flask, and PostgreSQL.

## Current checkout and order setup

Checkout, customer orders, cancellation, delivery, returns, and order reports
are now connected to PostgreSQL. Payments and refunds are simulated.

See [Ahanaf’s setup and testing guide](docs/Ahanaf_setup_and_testing.md)
and the [API contract](docs/api_contract.md) for the current implementation.

The older progress and demo-checkout sections below describe the initial
prototype and need team revision.

## Team

- Caden Walters
- Arish Ali
- Ahanaf Akif Islam (Nafio)

## Current progress

- React cart with quantity controls and item removal
- Cart saved locally between page refreshes
- Checkout form with shipping information
- Flask demo checkout validation
- Simulated approval and decline responses

The application currently uses sample parts.
Database access, authentication, inventory checks, and actual order
creation are not connected yet. No real payments are processed.

## Requirements

- Node.js 24 LTS and npm
- Python 3.9 or later
- Git

PostgreSQL setup instructions will be added when database integration
is ready.

## First-time setup

Clone the repository:

```bash
git clone https://github.com/ahanafakif/csce4350-Auto-Parts.git
cd csce4350-Auto-Parts
```

### Backend — macOS/Linux

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

### Backend — Windows PowerShell

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

### Frontend

In a separate terminal, starting from the repository root:

```bash
cd frontend
npm ci
```

## Run locally

Keep both servers running in separate terminals.

### Terminal 1 — Flask

From the backend folder, activate your Python environment, then run:

```bash
python -m flask --app app run --debug --port 5001
```

Health check: http://127.0.0.1:5001/api/health

Debug mode is for local development only.

### Terminal 2 — React

From the frontend folder:

```bash
npm run dev
```

Open the local address printed in the terminal, usually:
http://localhost:5173/

The Vite development server forwards `/api` requests to Flask on port 5001.

## Frontend checks

Run from the frontend folder:

```bash
npm run lint
npm run build
```

## Demo checkout

1. Adjust sample cart quantities.
2. Continue to checkout.
3. Enter fictional shipping details.
4. Choose demo approval or demo decline.
5. Click Preview checkout.

The preview validates input only. It does not create orders,
verify stock, calculate authoritative prices, or process payments.

The quantity limit of 999 is a temporary demo validation limit.

## Project folders

- frontend/ — React interface
- backend/ — Flask API
- database/ — database scripts, pending
- docs/ — project documentation

## Local files

Do not commit `.env`, `.venv`, or `node_modules`.
Commit dependency files, including `package-lock.json`
and `requirements.txt`, so teammates can reproduce the setup.
