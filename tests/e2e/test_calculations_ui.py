"""
Playwright end-to-end tests for the calculations dashboard (BREAD).

Each test creates a new user, logs in, opens /dashboard in a real browser,
and checks what the user sees.
"""

import uuid

import pytest
import requests
from playwright.sync_api import expect

BASE_URL = "http://localhost:8000"


def open_dashboard_logged_in(page):
    """Create a new user, log in, and open the dashboard with their token saved."""
    tag = uuid.uuid4().hex[:8]
    user = {"username": f"user_{tag}", "email": f"user_{tag}@example.com", "password": "secret123"}
    requests.post(f"{BASE_URL}/users/register", json=user)
    token = requests.post(
        f"{BASE_URL}/users/login", json={"email": user["email"], "password": user["password"]}
    ).json()["access_token"]

    # Save the token in the browser, the same way the login page does
    page.goto(f"{BASE_URL}/login")
    page.evaluate("token => localStorage.setItem('token', token)", token)
    page.goto(f"{BASE_URL}/dashboard")
    expect(page.locator("#empty")).to_be_visible()  # the (empty) list has loaded


def add_calculation(page, a, operation, b):
    """Fill in and submit the Add form."""
    page.fill("#add-a", a)
    page.select_option("#add-type", operation)
    page.fill("#add-b", b)
    page.click("#add-form button[type=submit]")


def first_row(page):
    """The first calculation in the table."""
    return page.locator("#calc-rows tr").first


# ---------- Positive tests ----------

@pytest.mark.e2e
def test_add_calculation(page, fastapi_server):
    """Adding a calculation shows it in the table with the right result."""
    open_dashboard_logged_in(page)
    add_calculation(page, "10", "Divide", "4")
    expect(page.locator("#message")).to_have_text("Calculation added.")
    expect(first_row(page).locator(".result")).to_have_text("2.5")


@pytest.mark.e2e
def test_browse_shows_all_calculations(page, fastapi_server):
    """Every calculation the user adds appears in the table."""
    open_dashboard_logged_in(page)
    add_calculation(page, "2", "Add", "3")
    expect(page.locator("#calc-rows tr")).to_have_count(1)
    add_calculation(page, "4", "Multiply", "5")
    expect(page.locator("#calc-rows tr")).to_have_count(2)


@pytest.mark.e2e
def test_read_calculation_details(page, fastapi_server):
    """View shows the details of one calculation."""
    open_dashboard_logged_in(page)
    add_calculation(page, "10", "Divide", "4")
    expect(page.locator("#calc-rows tr")).to_have_count(1)
    first_row(page).get_by_role("button", name="View").click()
    expect(page.locator("#details-text")).to_contain_text("10 ÷ 4 = 2.5")


@pytest.mark.e2e
def test_edit_calculation(page, fastapi_server):
    """Editing updates the result, and the change is saved in the database."""
    open_dashboard_logged_in(page)
    add_calculation(page, "10", "Divide", "4")
    expect(page.locator("#calc-rows tr")).to_have_count(1)

    first_row(page).get_by_role("button", name="Edit").click()
    page.fill("#edit-b", "5")
    page.select_option("#edit-type", "Multiply")
    page.click("#edit-form button[type=submit]")
    expect(page.locator("#message")).to_have_text("Calculation updated.")
    expect(first_row(page).locator(".result")).to_have_text("50")

    # Reload the page to confirm the change was saved
    page.reload()
    expect(first_row(page).locator(".result")).to_have_text("50")


@pytest.mark.e2e
def test_delete_calculation(page, fastapi_server):
    """Deleting removes the calculation from the table."""
    open_dashboard_logged_in(page)
    add_calculation(page, "2", "Add", "3")
    expect(page.locator("#calc-rows tr")).to_have_count(1)

    first_row(page).get_by_role("button", name="Delete").click()
    expect(page.locator("#message")).to_have_text("Calculation deleted.")
    expect(page.locator("#calc-rows tr")).to_have_count(0)
    expect(page.locator("#empty")).to_be_visible()


# ---------- Negative tests ----------

@pytest.mark.e2e
@pytest.mark.parametrize("a, operation, b, expected_error", [
    ("abc", "Add", "2", "Please enter valid numbers for both fields."),
    ("", "Add", "2", "Please enter valid numbers for both fields."),
    ("10", "Divide", "0", "Cannot divide by zero."),
])
def test_add_invalid_input(page, fastapi_server, a, operation, b, expected_error):
    """Invalid input shows an error and nothing is saved."""
    open_dashboard_logged_in(page)
    add_calculation(page, a, operation, b)
    expect(page.locator("#message")).to_have_text(expected_error)
    expect(page.locator("#calc-rows tr")).to_have_count(0)


@pytest.mark.e2e
def test_edit_invalid_input(page, fastapi_server):
    """Editing with invalid input shows an error and keeps the old result."""
    open_dashboard_logged_in(page)
    add_calculation(page, "10", "Divide", "4")
    expect(page.locator("#calc-rows tr")).to_have_count(1)

    first_row(page).get_by_role("button", name="Edit").click()
    page.fill("#edit-b", "xyz")
    page.click("#edit-form button[type=submit]")
    expect(page.locator("#message")).to_have_text("Please enter valid numbers for both fields.")
    expect(first_row(page).locator(".result")).to_have_text("2.5")


@pytest.mark.e2e
def test_dashboard_without_login(page, fastapi_server):
    """Without a token, the dashboard asks the user to log in."""
    page.goto(f"{BASE_URL}/dashboard")
    expect(page.locator("#message")).to_have_text("Please log in to see your calculations.")
    expect(page.locator("#app")).to_be_hidden()


@pytest.mark.e2e
def test_dashboard_with_invalid_token(page, fastapi_server):
    """A bad token gets a 401 from the server, and the page logs the user out."""
    page.goto(f"{BASE_URL}/login")
    page.evaluate("localStorage.setItem('token', 'not-a-real-token')")
    page.goto(f"{BASE_URL}/dashboard")
    expect(page.locator("#message")).to_have_text("Your session has expired. Please log in again.")
    expect(page.locator("#app")).to_be_hidden()
    assert page.evaluate("localStorage.getItem('token')") is None


@pytest.mark.e2e
def test_log_out(page, fastapi_server):
    """Logging out removes the token and hides the calculations."""
    open_dashboard_logged_in(page)
    page.click("#logout")
    expect(page.locator("#message")).to_have_text("You have been logged out.")
    assert page.evaluate("localStorage.getItem('token')") is None