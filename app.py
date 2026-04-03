from flask import Flask, render_template, request, redirect, session
import sqlite3
from datetime import datetime
import numpy as np
from sklearn.linear_model import LinearRegression
app = Flask(__name__)
app.secret_key = "secret123"

# DB connection
def get_db():
    return sqlite3.connect("database.db")

# Initialize DB
def init_db():
    conn = get_db()
    c = conn.cursor()

    c.execute("CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, username TEXT, password TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS slots (id INTEGER PRIMARY KEY, slot_number INTEGER, status TEXT)")
    c.execute("""CREATE TABLE IF NOT EXISTS bookings (
                id INTEGER PRIMARY KEY,
                username TEXT,
                vehicle_number TEXT,
                slot_number INTEGER,
                entry_time TEXT,
                exit_time TEXT,
                fee REAL)""")

    # Create 10 slots
    c.execute("SELECT COUNT(*) FROM slots")
    if c.fetchone()[0] == 0:
        for i in range(1, 11):
            c.execute("INSERT INTO slots (slot_number, status) VALUES (?, ?)", (i, "Available"))

    conn.commit()
    conn.close()

init_db()

# Home
@app.route('/')
def home():
    return redirect('/login')

# Register
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        u = request.form['username']
        p = request.form['password']
        conn = get_db()
        conn.execute("INSERT INTO users (username, password) VALUES (?,?)", (u, p))
        conn.commit()
        conn.close()
        return redirect('/login')
    return render_template('register.html')

# Login
@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        u = request.form['username']
        p = request.form['password']
        conn = get_db()
        user = conn.execute("SELECT * FROM users WHERE username=? AND password=?", (u,p)).fetchone()
        conn.close()
        if user:
            session['user'] = u
            return redirect('/dashboard')
    return render_template('login.html')

# Dashboard
@app.route('/dashboard')
def dashboard():
    if 'user' not in session:
        return redirect('/login')

    conn = get_db()
    slots = conn.execute("SELECT * FROM slots").fetchall()
    total = len(slots)
    occupied = len([s for s in slots if s[2] == 'Occupied'])
    available = total - occupied
    conn.close()

    return render_template('dashboard.html', slots=slots, total=total, occupied=occupied, available=available)

# Book Slot
@app.route('/book/<int:id>', methods=['POST'])
def book(id):
    vehicle = request.form['vehicle']
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    conn = get_db()

    # Check if vehicle already parked
    existing = conn.execute(
        "SELECT * FROM bookings WHERE vehicle_number=? AND exit_time IS NULL",
        (vehicle,)
    ).fetchone()

    if existing:
        conn.close()
        return "Vehicle already parked!"

    conn.execute("UPDATE slots SET status='Occupied' WHERE id=?", (id,))
    conn.execute(
        "INSERT INTO bookings (username, vehicle_number, slot_number, entry_time) VALUES (?,?,?,?)",
        (session['user'], vehicle, id, now)
    )

    conn.commit()
    conn.close()

    return redirect('/dashboard')


# Release Slot
@app.route('/release/<int:id>')
def release(id):
    conn = get_db()

    booking = conn.execute(
        "SELECT * FROM bookings WHERE slot_number=? AND exit_time IS NULL",
        (id,)
    ).fetchone()

    if booking:
        entry = datetime.strptime(booking[4], "%Y-%m-%d %H:%M:%S")
        exit_time = datetime.now()

        duration = (exit_time - entry).seconds / 3600

        # Minimum ₹10 charge
        fee = max(10, round(duration * 10, 2))

        conn.execute(
            "UPDATE bookings SET exit_time=?, fee=? WHERE id=?",
            (exit_time.strftime("%Y-%m-%d %H:%M:%S"), fee, booking[0])
        )

    conn.execute("UPDATE slots SET status='Available' WHERE id=?", (id,))
    conn.commit()
    conn.close()

    return redirect('/dashboard')

# History
@app.route('/history')
def history():
    conn = get_db()
    data = conn.execute("SELECT * FROM bookings").fetchall()
    conn.close()
    return render_template('history.html', data=data)

# Search
@app.route('/search', methods=['GET','POST'])
def search():
    result = None
    if request.method == 'POST':
        v = request.form['vehicle']
        conn = get_db()
        result = conn.execute("SELECT * FROM bookings WHERE vehicle_number=?", (v,)).fetchall()
        conn.close()
    return render_template('search.html', result=result)

# Admin
@app.route('/admin')
def admin():
    conn = get_db()
    users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    bookings = conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0]
    conn.close()
    return render_template('admin.html', users=users, bookings=bookings)



#prediction
@app.route('/prediction')
def prediction():
    conn = get_db()

    data = conn.execute("SELECT entry_time FROM bookings").fetchall()
    conn.close()

    day_count = {}

    for row in data:
        date = row[0][:10]
        day_count[date] = day_count.get(date, 0) + 1

    # अगर data नहीं है
    if len(day_count) == 0:
        return render_template('prediction.html',
                               labels=["No Data"],
                               values=[0],
                               peak="No Data",
                               avg=0)

    days = list(range(1, len(day_count)+1))
    vehicles = list(day_count.values())

    import numpy as np
    from sklearn.linear_model import LinearRegression

    X = np.array(days).reshape(-1,1)
    y = np.array(vehicles)

    model = LinearRegression()
    model.fit(X, y)

    future_days = np.array(range(len(days)+1, len(days)+4)).reshape(-1,1)
    predictions = model.predict(future_days)

    labels = ["Next Day 1", "Next Day 2", "Next Day 3"]
    values = [round(v) for v in predictions]

    # 🔥 AI INSIGHTS
    peak_day = max(day_count, key=day_count.get)
    avg = round(sum(vehicles)/len(vehicles), 2)

    return render_template('prediction.html',
                           labels=labels,
                           values=values,
                           peak=peak_day,
                           avg=avg)


# Logout
@app.route('/logout')
def logout():
    session.pop('user', None)
    return redirect('/login')

if __name__ == '__main__':
    app.run(debug=True)