# Connects the backend to the local PostgreSQL database

import os
import psycopg
from dotenv import load_dotenv

load_dotenv()

def get_db_connection():
    return psycopg.connect(
        host="localhost",
        dbname="autoparts",
        user="postgres",
        password=os.getenv("DB_PASSWORD")
    )
