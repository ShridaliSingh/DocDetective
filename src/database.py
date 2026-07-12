import os
import sqlite3

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "..", "database", "docdetective.db")

def create_tables():
    #creates users and history tables
    connection = sqlite3.connect(DB_PATH)
    cursor = connection.cursor()

    cursor.execute("""CREATE TABLE IF NOT EXISTS users (
                            user_id INTEGER PRIMARY KEY AUTOINCREMENT, 
                            username TEXT NOT NULL UNIQUE,
                            password TEXT NOT NULL)
                   """)
    
    cursor.execute("""CREATE TABLE IF NOT EXISTS sessions (
                            user_id INTEGER NOT NULL, 
                            session_id INTEGER PRIMARY KEY AUTOINCREMENT,
                            session_name TEXT,
                            FOREIGN KEY(user_id) references users(user_id))
                   """)
    
    cursor.execute("""CREATE TABLE IF NOT EXISTS history (
                            history_id INTEGER PRIMARY KEY AUTOINCREMENT,
                            user_id INTEGER NOT NULL, 
                            session_id INTEGER NOT NULL,
                            question TEXT NOT NULL,
                            answer TEXT NOT NULL,
                            feedback TEXT,
                            FOREIGN KEY(user_id) references users(user_id)
                            FOREIGN KEY(session_id) references sessions(session_id) )
                   """)
    
    connection.commit()
    connection.close()

def add_user(username, password):
    #adds new user to database
    connection = sqlite3.connect(DB_PATH)
    cursor = connection.cursor()

    cursor.execute("INSERT INTO users (username,password) VALUES (? , ?)" ,
                    (username, password))

    connection.commit()
    connection.close()

def get_user(username):
    #gets existing user details from database
    connection = sqlite3.connect(DB_PATH)
    cursor = connection.cursor()

    cursor.execute("SELECT user_id, username, password FROM users WHERE username = ?" ,
                    (username,))
    result = cursor.fetchone() #returns only first row as a tuple, works because username is unique
    
    connection.close()

    return result

def add_history(user_id, session_id , question, answer):
    #adds one set of ques-ans to database
    connection = sqlite3.connect(DB_PATH)
    cursor = connection.cursor()

    cursor.execute("INSERT INTO history (user_id, session_id, question, answer) VALUES (?, ?, ?, ?)" , 
                    (user_id, session_id , question, answer))

    connection.commit()
    rowid = cursor.lastrowid #history_id
    connection.close()
    
    return rowid

def get_session_ids(user_id):
    #gets existing user sessions from database
    connection = sqlite3.connect(DB_PATH)
    cursor = connection.cursor()

    cursor.execute("SELECT session_id, session_name FROM sessions WHERE user_id = ?" ,
                    (user_id,))
    result = cursor.fetchall() #returns list of tuples of all session ids
    
    connection.close()

    return result

def get_session_history(user_id,session_id):
    #gets particular session history from database
    connection = sqlite3.connect(DB_PATH)
    cursor = connection.cursor()

    cursor.execute("SELECT question, answer, feedback FROM history WHERE user_id = ? AND session_id = ? ORDER BY history_id" ,
                    (user_id, session_id))
    result = cursor.fetchall() #returns list of tuples of all session rows
    
    connection.close()

    return result

def add_feedback(feedback,rowid):
    #adds one set feedback to database
    connection = sqlite3.connect(DB_PATH)
    cursor = connection.cursor()

    cursor.execute("UPDATE history SET feedback = ? WHERE history_id = ?" , 
                    (feedback,rowid))

    connection.commit()
    connection.close()

def add_session(user_id):
    #adds one set feedback to database
    connection = sqlite3.connect(DB_PATH)
    cursor = connection.cursor()

    cursor.execute("INSERT INTO sessions (user_id) VALUES (?)" ,
                    (user_id,))

    connection.commit()
    rowid = cursor.lastrowid #session_id as lastrowid returns primary key
    connection.close()

    return rowid

def update_session_name(session_id, session_name):
    #updates/adds session name to database
    connection = sqlite3.connect(DB_PATH)
    cursor = connection.cursor()

    cursor.execute("UPDATE sessions SET session_name = ? WHERE session_id = ?" , 
                    (session_name,session_id))

    connection.commit()
    connection.close()


  