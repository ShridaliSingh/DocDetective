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
    
    cursor.execute("""CREATE TABLE IF NOT EXISTS history (
                            history_id INTEGER PRIMARY KEY AUTOINCREMENT,
                            user_id INTEGER NOT NULL, 
                            session_id INTEGER NOT NULL,
                            question TEXT NOT NULL,
                            answer TEXT NOT NULL,
                            feedback TEXT,
                            FOREIGN KEY(user_id) references users(user_id) )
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
    #gets existing usernames from database
    connection = sqlite3.connect(DB_PATH)
    cursor = connection.cursor()

    cursor.execute("SELECT user_id, username FROM users WHERE username = ?" ,
                    (username,))
    result = cursor.fetchone() #returns only first row, works because username is unique
    
    connection.close()

    return result

def add_history(user_id, session_id , question, answer, feedback):
    #adds one set of ques-ans to database
    connection = sqlite3.connect(DB_PATH)
    cursor = connection.cursor()

    cursor.execute("INSERT INTO history (user_id, session_id, question, answer, feedback) VALUES (?, ?, ?, ?, ?)" , 
                    (user_id, session_id , question, answer, feedback))

    connection.commit()
    connection.close()

def get_session_ids(user_id):
    #gets existing user sessions from database
    connection = sqlite3.connect(DB_PATH)
    cursor = connection.cursor()

    cursor.execute("SELECT DISTINCT session_id FROM history WHERE user_id = ?" ,
                    (user_id,))
    result = cursor.fetchall() #returns list of all session ids
    
    connection.close()

    return result

def get_session_history(user_id,session_id):
    #gets particular session history from database
    connection = sqlite3.connect(DB_PATH)
    cursor = connection.cursor()

    cursor.execute("SELECT question, answer FROM history WHERE user_id = ? AND session_id = ? ORDER BY history_id" ,
                    (user_id, session_id))
    result = cursor.fetchall() #returns list of all session rows
    
    connection.close()

    return result
