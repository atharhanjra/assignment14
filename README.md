# FastAPI Calculator with Secure User Model

A FastAPI calculator app with a secure user model, built for Module 10. Users are stored in PostgreSQL with SQLAlchemy, user data is validated with Pydantic, and passwords are hashed with bcrypt before they are saved. GitHub Actions tests the code, scans the Docker image, and pushes it to Docker Hub.

## Docker Hub

Image: **https://hub.docker.com/r/atharhanjra/assignment14**

```
docker pull atharhanjra/assignment14:latest
docker run -p 8000:8000 atharhanjra/assignment14:latest
```

Then open http://localhost:8000.

## What's Included

- **User model** (`app/models/user.py`): `username`, `email`, `password_hash`, and `created_at`, with unique constraints on username and email
- **Pydantic schemas** (`app/schemas/user.py`): `UserCreate` (username, valid email, password) and `UserRead` (never includes the password or hash)
- **Password hashing** (`app/security.py`): `hash_password` and `verify_password` using bcrypt
- **User functions** (`app/user_service.py`): `create_user` saves only the hashed password; `authenticate_user` checks a login

## Calculation Model (Module 11)

- **Model** (`app/models/calculation.py`): `id`, `a`, `b`, `type`, `result`, and `user_id` (a foreign key to `users`). The result is computed once and stored.
- **Schemas** (`app/schemas/calculation.py`): `CalculationCreate` only allows Add, Sub, Multiply, or Divide, and rejects dividing by zero; `CalculationRead` returns the saved calculation.
- **Factory** (`app/calculation_factory.py`): `CalculationFactory` picks the right operation for each type.

To run only the calculation tests:

    pytest tests/unit/test_calculation_factory.py tests/unit/test_calculation_schemas.py tests/integration/test_calculation_db.py

## API Routes (Module 12)

**Users** (`app/routes/users.py`)

| Method | Route | What it does |
|---|---|---|
| POST | `/users/register` | Create a user (password is hashed). Returns 201, or 400 if the username/email is taken |
| POST | `/users/login` | Check username and password. Returns 200, or 401 if they don't match |

**Calculations** (`app/routes/calculations.py`)

| Method | Route | What it does |
|---|---|---|
| GET | `/calculations` | Browse all calculations |
| GET | `/calculations/{id}` | Read one calculation (404 if not found) |
| PUT | `/calculations/{id}` | Edit a calculation and recompute its result |
| POST | `/calculations` | Add a calculation for an existing user (201) |
| DELETE | `/calculations/{id}` | Delete a calculation (204) |

Invalid data (bad email, unknown type, dividing by zero) returns 400.

## Manual Checks with OpenAPI

1. Start the database and the app:
   docker compose up -d db
   python main.py
2. Open http://127.0.0.1:8000/docs
3. For each route, click it, then **Try it out**, enter the JSON, and click **Execute**:
   - Register: `{"username": "alice", "email": "alice@example.com", "password": "secret123"}`
   - Login: `{"username": "alice", "password": "secret123"}`
   - Add: `{"a": 10, "b": 4, "type": "Divide", "user_id": 1}`
   - Browse: no body needed
4. Check the **Server response** code and body.

To run only the route integration tests:

    pytest tests/integration/test_routes.py

## JWT Login and Registration (Module 13)

- `POST /users/register` creates a user with a hashed password (201).
- `POST /users/login` takes an email and password and returns a JWT, or 401 for wrong credentials.
- `GET /users/me` returns the logged-in user and requires `Authorization: Bearer <token>`.

### Running the Front-End

1. Start the database and the app:
   docker compose up -d db
   python main.py

2. Open http://127.0.0.1:8000/register to create an account, then http://127.0.0.1:8000/login to log in.

Both pages check your input in the browser first (email format, password length, matching passwords), and the server checks it again with Pydantic. After logging in, the token is saved in `localStorage` and used to load your details from `/users/me`.

### Running the Playwright Tests

Make sure the database is running and nothing else is using port 8000 (the tests start their own server), then run:

    pytest tests/e2e/ -v

These open the pages in a browser and check valid registration and login, plus error cases: short password, invalid email, mismatched passwords, duplicate user, and wrong password.

## Calculations Dashboard (Module 14)

All calculation routes now require a JWT, and each user can only see and change their own calculations.

| Method | Route | What it does |
|---|---|---|
| GET | `/calculations` | Browse the logged-in user's calculations |
| GET | `/calculations/{id}` | Read one calculation |
| PUT | `/calculations/{id}` | Edit a calculation and recompute its result |
| POST | `/calculations` | Add a calculation |
| DELETE | `/calculations/{id}` | Delete a calculation |

No token returns 401. Another user's calculation returns 404.

### Running the Application

1. Start the database and the app:
   ```
   docker compose up -d db
   python main.py
   ```
2. Register at http://127.0.0.1:8000/register, then log in at http://127.0.0.1:8000/login.
3. Open http://127.0.0.1:8000/dashboard to add, view, edit, and delete calculations.

The dashboard checks input in the browser first (numbers only, a valid operation, no dividing by zero), and the server checks it again with Pydantic.

### Running the Dashboard Tests

With the database running and nothing else on port 8000:

    pytest tests/e2e/test_calculations_ui.py -v --no-cov

## Running the Tests Locally

1. Set up the project:
   ```
   git clone https://github.com/atharhanjra/assignment14.git
   cd assignment14
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   python -m playwright install --with-deps chromium
   ```
2. Start the PostgreSQL database (Docker Desktop must be running):
   ```
   docker compose up -d db
   ```
3. Run the tests:
   ```
   pytest
   ```
   Or by type:
   ```
   pytest tests/unit/
   pytest tests/integration/
   pytest tests/e2e/
   ```

- **Unit tests** check hashing and schema validation.
- **Integration tests** use the real PostgreSQL database to check user creation, duplicate usernames and emails, invalid emails, and login.
- **End-to-end tests** use Playwright to test the calculator in a browser.

## CI/CD Pipeline

The workflow in `.github/workflows/test.yml` runs on every push to `main`:

1. **test:** runs all tests with a PostgreSQL service container
2. **security:** builds the Docker image and scans it with Trivy
3. **deploy:** pushes the image to Docker Hub as `atharhanjra/assignment14`