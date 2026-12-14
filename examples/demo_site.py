"""A small local target with routes, forms and instrumented metrics.

Run: python -m examples.demo_site
Register: http://127.0.0.1:8010
"""
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
import uvicorn

app = FastAPI(title="QA Demo Site")


def page(title, body):
    return HTMLResponse("<!doctype html><html><head><title>" + title +
      "</title></head><body><nav><a href='/'>Overview</a> | "
      "<a href='/orders'>Orders</a> | <a href='/customers'>Customers</a> | "
      "<a href='/form'>Form</a></nav><h1>" + title + "</h1>" + body +
      "</body></html>")


@app.get("/")
def home():
    return page("QA Demo Dashboard", "<h2>Business overview</h2>"
                "<p>Operations are available.</p><strong data-qa-value='open_orders'>18</strong>")


@app.get("/orders")
def orders():
    return page("Orders", "<h2>Current orders</h2><p>Browse orders</p>"
                "<input id='filter' name='search' placeholder='Filter orders'>"
                "<strong data-qa-value='order_total'>1540.20</strong>")


@app.get("/customers")
def customers():
    return page("Customers", "<h2>Customer list</h2>"
                "<span data-qa-value='customer_count'>42</span>")


@app.get("/form")
def form():
    return page("Request Form", "<form><label>Name<input id='customer' name='customer'></label>"
                "<label>Type<select id='type'><option>Normal</option></select></label>"
                "<button type='button'>Review</button></form>")


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8010)
