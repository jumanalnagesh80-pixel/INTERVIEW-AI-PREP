#!/usr/bin/env python3
"""
PrepMate AI — All-in-One Single File Application (ZERO DEPENDENCIES)
=====================================================================
Interview prep + Competitive exams + Adaptive practice + Analytics.
Built & owned by NAGESH JUMANAL.

Tech: Python 3.10+ stdlib only · http.server · sqlite3 · No pip required!
Run:  python3 app_single.py
      → http://localhost:8000 (frontend + API)
"""

import hashlib
import hmac
import json
import os
import random
import re
import secrets
import sqlite3
import struct
import sys
import time
import base64
import threading
from datetime import datetime, timedelta
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
from typing import Optional

# ══════════════════════════════════════════════════════════════════════════════
# CONFIGURATION
# ══════════════════════════════════════════════════════════════════════════════

DATABASE_FILE = os.getenv("DATABASE_FILE", "prepmate.db")
JWT_SECRET = os.getenv("JWT_SECRET", "prepmate-secret-change-in-production")
OWNER_NAME = os.getenv("OWNER_NAME", "NAGESH JUMANAL")
OWNER_EMAIL = os.getenv("OWNER_EMAIL", "nagesh.jumanal@aceterview.app")
OWNER_PASSWORD = os.getenv("OWNER_PASSWORD", "ChangeMeOwner!2026")
APP_PORT = int(os.getenv("PORT", "8000"))


# ══════════════════════════════════════════════════════════════════════════════
# SIMPLE JWT (HMAC-SHA256, no external deps)
# ══════════════════════════════════════════════════════════════════════════════

def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()

def _b64url_decode(s: str) -> bytes:
    s += "=" * (4 - len(s) % 4)
    return base64.urlsafe_b64decode(s)

def create_token(user_id: int) -> str:
    header = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    exp = int(time.time()) + 7 * 24 * 3600  # 7 days
    payload = _b64url_encode(json.dumps({"sub": str(user_id), "exp": exp}).encode())
    sig = hmac.new(JWT_SECRET.encode(), f"{header}.{payload}".encode(), hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64url_encode(sig)}"

def decode_token(token: str) -> Optional[int]:
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        header, payload, sig = parts
        expected_sig = hmac.new(JWT_SECRET.encode(), f"{header}.{payload}".encode(), hashlib.sha256).digest()
        actual_sig = _b64url_decode(sig)
        if not hmac.compare_digest(expected_sig, actual_sig):
            return None
        data = json.loads(_b64url_decode(payload))
        if data.get("exp", 0) < time.time():
            return None
        return int(data["sub"])
    except Exception:
        return None

# ══════════════════════════════════════════════════════════════════════════════
# PASSWORD HASHING (SHA-256 + salt, no bcrypt needed)
# ══════════════════════════════════════════════════════════════════════════════

def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    h = hashlib.sha256((salt + password).encode()).hexdigest()
    return f"{salt}${h}"

def verify_password(password: str, hashed: str) -> bool:
    try:
        salt, h = hashed.split("$", 1)
        return hashlib.sha256((salt + password).encode()).hexdigest() == h
    except Exception:
        return False


# ══════════════════════════════════════════════════════════════════════════════
# DATABASE SETUP
# ══════════════════════════════════════════════════════════════════════════════

def get_db():
    conn = sqlite3.connect(DATABASE_FILE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn

def init_db():
    conn = get_db()
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        email TEXT UNIQUE NOT NULL,
        name TEXT NOT NULL,
        hashed_password TEXT NOT NULL,
        plan TEXT DEFAULT 'free',
        role TEXT DEFAULT 'user',
        xp INTEGER DEFAULT 0,
        streak_days INTEGER DEFAULT 0,
        avatar_url TEXT,
        last_login_at TEXT,
        created_at TEXT DEFAULT (datetime('now'))
    );
    CREATE TABLE IF NOT EXISTS questions (
        id TEXT PRIMARY KEY,
        round TEXT NOT NULL,
        text TEXT NOT NULL,
        difficulty TEXT DEFAULT 'Medium',
        tags TEXT DEFAULT '[]',
        expected TEXT DEFAULT '[]'
    );
    CREATE TABLE IF NOT EXISTS sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER REFERENCES users(id),
        type TEXT NOT NULL,
        role TEXT NOT NULL,
        company TEXT,
        score INTEGER DEFAULT 0,
        duration_sec INTEGER DEFAULT 0,
        breakdown TEXT DEFAULT '{}',
        notes TEXT DEFAULT '[]',
        created_at TEXT DEFAULT (datetime('now'))
    );
    CREATE TABLE IF NOT EXISTS exams (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        company TEXT,
        category TEXT NOT NULL,
        description TEXT DEFAULT '',
        duration_min INTEGER DEFAULT 30,
        total_questions INTEGER DEFAULT 20,
        difficulty TEXT DEFAULT 'Medium',
        sections TEXT DEFAULT '[]',
        color TEXT DEFAULT '',
        icon TEXT DEFAULT ''
    );
    CREATE TABLE IF NOT EXISTS exam_questions (
        id TEXT PRIMARY KEY,
        exam_id TEXT REFERENCES exams(id),
        section TEXT NOT NULL,
        text TEXT NOT NULL,
        options TEXT DEFAULT '[]',
        correct_index INTEGER DEFAULT 0,
        explanation TEXT DEFAULT '',
        difficulty TEXT DEFAULT 'Medium'
    );
    CREATE TABLE IF NOT EXISTS exam_attempts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER REFERENCES users(id),
        exam_id TEXT REFERENCES exams(id),
        score INTEGER DEFAULT 0,
        correct INTEGER DEFAULT 0,
        total INTEGER DEFAULT 0,
        section_scores TEXT DEFAULT '{}',
        duration_sec INTEGER DEFAULT 0,
        answers TEXT DEFAULT '[]',
        created_at TEXT DEFAULT (datetime('now'))
    );
    CREATE TABLE IF NOT EXISTS practice_answers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER REFERENCES users(id),
        question_id TEXT,
        section TEXT,
        picked INTEGER DEFAULT -1,
        is_correct INTEGER DEFAULT 0,
        time_taken_ms INTEGER DEFAULT 0,
        streak_at_answer INTEGER DEFAULT 0,
        created_at TEXT DEFAULT (datetime('now'))
    );
    CREATE TABLE IF NOT EXISTS bookmarks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER REFERENCES users(id),
        exam_id TEXT,
        question_id TEXT,
        note TEXT DEFAULT '',
        created_at TEXT DEFAULT (datetime('now'))
    );
    CREATE TABLE IF NOT EXISTS resume_analyses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        target_role TEXT,
        overall INTEGER DEFAULT 0,
        breakdown TEXT DEFAULT '{}',
        summary TEXT DEFAULT '',
        created_at TEXT DEFAULT (datetime('now'))
    );
    """)
    conn.commit()
    conn.close()


# ══════════════════════════════════════════════════════════════════════════════
# SCORING ENGINE
# ══════════════════════════════════════════════════════════════════════════════

FILLERS = {"um", "uh", "like", "basically", "actually", "literally"}
HEDGES = ("maybe", "i think", "i guess", "probably", "not sure", "kind of")
STAR_MARKERS = ("situation", "task", "action", "result", "first", "second", "finally", "for example")

def _clamp(n, lo=0, hi=100):
    return int(max(lo, min(hi, n)))

def score_answer(answer: str, expected=(), question: str = "") -> dict:
    text = (answer or "").strip().lower()
    words = [w for w in re.split(r"\s+", text) if w]
    wc = len(words)
    filler_hits = sum(1 for w in words if re.sub(r"[^a-z]", "", w) in FILLERS)
    filler_ratio = (filler_hits / wc) if wc else 0
    filler_words = _clamp(100 - filler_ratio * 800)
    q_kw = [w for w in re.split(r"\W+", question.lower()) if len(w) > 4]
    hints = [h.lower() for h in expected] + q_kw
    matched = sum(1 for h in hints if h and h in text)
    relevance = _clamp(40 + (matched / max(1, len(hints))) * 60) if hints else _clamp(40 + min(60, wc / 2))
    depth_base = 30 if wc < 25 else (55 if wc < 60 else (80 if wc < 140 else 90))
    depth = _clamp(depth_base + (5 if re.search(r"\d", text) else 0))
    structure_hits = sum(1 for m in STAR_MARKERS if m in text)
    structure = _clamp(40 + structure_hits * 12)
    sentences = [s for s in re.split(r"[.!?]", answer or "") if s.strip()]
    avg_len = (wc / len(sentences)) if sentences else 0
    clarity = 30 if avg_len == 0 else (60 if avg_len < 8 else (90 if avg_len < 22 else (70 if avg_len < 35 else 50)))
    hedge_hits = sum(1 for h in HEDGES if h in text)
    confidence = _clamp(85 - hedge_hits * 8 - filler_ratio * 200)
    overall = _clamp(relevance*.30 + depth*.20 + clarity*.15 + structure*.15 + confidence*.10 + filler_words*.10)
    notes = []
    if wc < 25: notes.append("Answer is too short - aim for 60-120 words.")
    if filler_ratio > 0.05: notes.append(f"Reduce filler words ({filler_hits} detected).")
    if structure_hits == 0 and re.search(r"tell me about|describe a time|conflict|failed", question, re.I):
        notes.append("Use STAR framework: Situation -> Task -> Action -> Result.")
    if hints and matched < max(1, len(hints) // 3): notes.append("Address the core question more directly.")
    if hedge_hits >= 2: notes.append("Sound more decisive - avoid 'I think', 'maybe'.")
    if not notes: notes.append("Strong answer - keep this energy!")
    return {"overall": overall, "clarity": int(clarity), "relevance": int(relevance), "depth": int(depth),
            "confidence": int(confidence), "structure": int(structure), "filler_words": filler_words, "notes": notes[:6]}

def analyze_resume(text: str, target: str) -> dict:
    ROLE_KW = {"software engineer": ["distributed systems", "unit tests", "code review", "system design", "scalability"],
               "frontend": ["accessibility", "performance", "lighthouse", "design system", "responsive"],
               "backend": ["microservices", "queues", "indexing", "caching", "observability"]}
    SKILLS = ["JavaScript","TypeScript","React","Next.js","Node.js","Python","Java","SQL","PostgreSQL","MongoDB","AWS","Docker","Kubernetes","REST","GraphQL","Git","CI/CD"]
    tlc = text.lower()
    detected = [s for s in SKILLS if s.lower() in tlc][:8]
    matched_key = next((k for k in ROLE_KW if k in target.lower()), "software engineer")
    expected = ROLE_KW[matched_key]
    missing = [k for k in expected if k not in tlc][:5]
    ats = _clamp(60 + (10 if text.count("\n") > 10 else 0))
    impact = _clamp(55 + (18 if re.search(r"(\d+%|\breduced|increased|launched|shipped)", text, re.I) else 0))
    clarity = _clamp(60 + (18 if 1500 < len(text) < 4500 else 0))
    keywords = _clamp(40 + (len(expected) - len(missing)) * 12)
    overall = round((ats + impact + clarity + keywords) / 4)
    return {"overall": overall, "ats": ats, "impact": impact, "clarity": clarity, "keywords": keywords,
            "detected_skills": detected or ["Communication", "Problem Solving"],
            "missing_keywords": missing or ["impact metrics"],
            "strengths": ["Clear structure", "Recent stack matches role", "Action-verb bullets"],
            "improvements": [{"title": "Add quantified outcomes", "detail": "Replace generic phrases with numbers.", "severity": "high"},
                             {"title": f"Surface '{missing[0] if missing else 'metrics'}' earlier", "detail": "ATS expects this.", "severity": "high"}],
            "summary": f"Resume scores {overall}/100 against {target}. Quantify impact for biggest boost."}


# ══════════════════════════════════════════════════════════════════════════════
# SEED DATA
# ══════════════════════════════════════════════════════════════════════════════

INTERVIEW_QUESTIONS = [
    {"id":"hr-1","round":"HR","difficulty":"Easy","text":"Tell me about yourself.","tags":["intro"],"expected":["concise pitch","skills","experience"]},
    {"id":"hr-2","round":"HR","difficulty":"Easy","text":"Why do you want to work at this company?","tags":["motivation"],"expected":["company research","alignment"]},
    {"id":"hr-3","round":"HR","difficulty":"Medium","text":"What is your biggest weakness?","tags":["self-aware"],"expected":["honest weakness","action plan"]},
    {"id":"hr-4","round":"HR","difficulty":"Medium","text":"Where do you see yourself in 5 years?","tags":["goals"],"expected":["growth plan","role link"]},
    {"id":"hr-5","round":"HR","difficulty":"Easy","text":"Why should we hire you?","tags":["pitch"],"expected":["unique value","fit"]},
    {"id":"bh-1","round":"Behavioral","difficulty":"Medium","text":"Describe a time you faced a difficult deadline.","tags":["STAR"],"expected":["Situation","Task","Action","Result"]},
    {"id":"bh-2","round":"Behavioral","difficulty":"Medium","text":"Tell me about a conflict with a teammate.","tags":["STAR"],"expected":["empathy","communication","outcome"]},
    {"id":"bh-3","round":"Behavioral","difficulty":"Hard","text":"Tell me about a time you failed.","tags":["STAR"],"expected":["accountability","lesson","change"]},
    {"id":"bh-4","round":"Behavioral","difficulty":"Medium","text":"Describe a project you led end-to-end.","tags":["leadership"],"expected":["scope","ownership","result"]},
    {"id":"tech-1","round":"Technical","difficulty":"Easy","text":"Explain SQL vs NoSQL databases.","tags":["db"],"expected":["schema","scaling","use-cases"]},
    {"id":"tech-2","round":"Technical","difficulty":"Medium","text":"What happens when you type a URL and press enter?","tags":["web"],"expected":["DNS","TCP","HTTPS","render"]},
    {"id":"tech-3","round":"Technical","difficulty":"Medium","text":"Explain REST vs GraphQL.","tags":["api"],"expected":["over-fetch","schema","tooling"]},
    {"id":"tech-4","round":"Technical","difficulty":"Hard","text":"How would you scale to 1M concurrent users?","tags":["scale"],"expected":["LB","cache","sharding","queue"]},
    {"id":"tech-5","round":"Technical","difficulty":"Medium","text":"Explain Big-O for binary search and quicksort.","tags":["dsa"],"expected":["O(log n)","O(n log n)"]},
    {"id":"sd-1","round":"System Design","difficulty":"Hard","text":"Design a URL shortener like bit.ly.","tags":["design"],"expected":["hashing","db","redirect"]},
    {"id":"sd-2","round":"System Design","difficulty":"Hard","text":"Design a chat app like WhatsApp.","tags":["design"],"expected":["websocket","fanout","storage"]},
    {"id":"co-1","round":"Coding","difficulty":"Easy","text":"Reverse a string in-place.","tags":["string"],"expected":["two pointer","O(n)"]},
    {"id":"co-2","round":"Coding","difficulty":"Medium","text":"Find first non-repeating character.","tags":["string"],"expected":["hashmap","single pass"]},
]

def _q(qid, section, text, options, correct_index, explanation="", difficulty="Medium"):
    return {"id":qid,"section":section,"text":text,"options":options,"correct_index":correct_index,"explanation":explanation,"difficulty":difficulty}

QUANT = [
    _q("q-quant-1","Quantitative","If a train travels 360km in 4 hours, speed in m/s?",["20","25","30","15"],1,"90km/h=25m/s","Easy"),
    _q("q-quant-2","Quantitative","CI on Rs.10000 at 10% for 2 years:",["Rs.2000","Rs.2100","Rs.2110","Rs.2210"],1,"10000*(1.1^2-1)=2100"),
    _q("q-quant-3","Quantitative","Average of first 50 natural numbers:",["25","25.5","26","24.5"],1,"1275/50=25.5","Easy"),
    _q("q-quant-4","Quantitative","Man rows 6km/h still, river 2km/h. 16km down+back:",["6h","5h","4h","8h"],0,"16/8+16/4=6"),
    _q("q-quant-5","Quantitative","20% of number is 60, what is 75%?",["180","200","225","250"],2,"300*0.75=225","Easy"),
    _q("q-quant-6","Quantitative","Probability of sum 7 with two dice:",["1/6","1/9","5/36","7/36"],0,"6/36=1/6"),
    _q("q-quant-7","Quantitative","A+B in 12 days, A alone 20. B alone?",["20","30","25","15"],1,"1/12-1/20=1/30"),
    _q("q-quant-8","Quantitative","15% of 240?",["30","32","36","40"],2,"0.15*240=36","Easy"),
]
LOGICAL = [
    _q("q-log-1","Logical Reasoning","Missing: 2,6,12,20,30,?",["40","42","44","46"],1,"Diffs: 4,6,8,10,12","Easy"),
    _q("q-log-2","Logical Reasoning","CAT=3-1-20, DOG=?",["4-15-7","4-12-7","5-15-7","4-15-8"],0,"D=4,O=15,G=7","Easy"),
    _q("q-log-3","Logical Reasoning","40 students, Rahul 12th from left. From right?",["28","29","30","27"],1,"40-12+1=29","Easy"),
    _q("q-log-4","Logical Reasoning","All cats are dogs. All dogs are mammals.",["All cats are mammals","Some mammals not cats","Both","None"],2,"Both follow"),
    _q("q-log-5","Logical Reasoning","Odd out: 121,144,169,200,225",["121","169","200","225"],2,"200 not perfect square","Easy"),
    _q("q-log-6","Logical Reasoning","Series: A,C,F,J,?",["O","M","N","L"],0,"Skip 1,2,3,4->+5=O"),
    _q("q-log-7","Logical Reasoning","1,4,9,16,25,?",["30","36","49","64"],1,"6^2=36","Easy"),
    _q("q-log-8","Logical Reasoning","MONDAY=ONODBZ, FRIDAY=?",["GSJEBZ","HSJEBZ","GTJEBZ","GSKFBZ"],0,"Each+1","Hard"),
]
VERBAL = [
    _q("q-ver-1","Verbal English","Synonym of Eloquent:",["Silent","Articulate","Rude","Dull"],1,"Articulate","Easy"),
    _q("q-ver-2","Verbal English","Antonym of Benevolent:",["Generous","Kind","Malevolent","Friendly"],2,"Malevolent","Easy"),
    _q("q-ver-3","Verbal English","Error: 'She don't like coffee'",["She","don't","like","coffee"],1,"doesn't","Easy"),
    _q("q-ver-4","Verbal English","He is good ___ mathematics.",["in","at","on","with"],1,"Good at","Easy"),
    _q("q-ver-5","Verbal English","Correct spelling:",["Recieve","Receive","Receeve","Recive"],1,"i before e after c","Easy"),
    _q("q-ver-6","Verbal English","'Bite the bullet' means:",["Eat metal","Endure pain bravely","Snack","Shoot well"],1,"Face hardship"),
    _q("q-ver-7","Verbal English","Passive: 'Cat chased mouse'",["Mouse chased cat","Mouse was chased by cat","Mouse chasing","Cat was chased"],1,"Passive form","Easy"),
    _q("q-ver-8","Verbal English","___ honest man is respected.",["A","An","The","No article"],1,"Vowel sound->An","Easy"),
]
CODING_MCQ = [
    _q("q-cod-1","Programming","Binary search complexity:",["O(n)","O(log n)","O(n log n)","O(1)"],1,"Halving","Easy"),
    _q("q-cod-2","Programming","LIFO data structure?",["Queue","Stack","Heap","Tree"],1,"Stack","Easy"),
    _q("q-cod-3","Programming","print(2**3**2) in Python:",["64","512","256","Error"],1,"2^9=512"),
    _q("q-cod-4","Programming","Worst case O(n^2) sort?",["Merge","Heap","Quicksort","All"],2,"Quicksort"),
    _q("q-cod-5","Programming","NOT OOP principle?",["Encapsulation","Polymorphism","Compilation","Inheritance"],2,"Compilation","Easy"),
    _q("q-cod-6","Programming","SQL filter AFTER aggregation?",["WHERE","HAVING","GROUP BY","ORDER BY"],1,"HAVING"),
    _q("q-cod-7","Programming","Hashmap avg lookup:",["O(1)","O(log n)","O(n)","O(n^2)"],0,"Constant","Easy"),
    _q("q-cod-8","Programming","Root between left&right traversal?",["Pre","In-order","Post","Level"],1,"In-order"),
]
GK_INDIA = [
    _q("q-gk-1","General Knowledge","Father of Indian Constitution?",["Gandhi","B.R. Ambedkar","Nehru","Patel"],1,"Ambedkar","Easy"),
    _q("q-gk-2","General Knowledge","Article abolishing untouchability?",["14","17","19","21"],1,"Article 17"),
    _q("q-gk-3","General Knowledge","Right to Education article?",["21","21A","19A","32"],1,"Article 21A"),
    _q("q-gk-4","General Knowledge","First woman PM of India?",["Sarojini Naidu","Pratibha Patil","Indira Gandhi","Sushma Swaraj"],2,"Indira Gandhi","Easy"),
    _q("q-gk-5","General Knowledge","Longest river in India?",["Yamuna","Brahmaputra","Ganga","Godavari"],2,"Ganga","Easy"),
    _q("q-gk-6","General Knowledge","ISRO headquarters?",["Hyderabad","Bengaluru","Chennai","Trivandrum"],1,"Bengaluru","Easy"),
    _q("q-gk-7","General Knowledge","GST implemented on?",["1 Apr 2016","1 Jul 2017","1 Apr 2017","1 Jan 2018"],1,"1 July 2017","Easy"),
    _q("q-gk-8","General Knowledge","Head of state of India?",["PM","CJI","President","VP"],2,"President","Easy"),
]
BANKING = [
    _q("q-bk-1","Banking","RBI established?",["1935","1947","1949","1969"],0,"1 April 1935","Easy"),
    _q("q-bk-2","Banking","Repo Rate decided by?",["Finance Min","RBI Governor","MPC","SEBI"],2,"MPC"),
    _q("q-bk-3","Banking","CRR full form:",["Credit Reserve","Cash Reserve Ratio","Capital Reserve","Cash Receipt"],1,"Cash Reserve Ratio","Easy"),
    _q("q-bk-4","Banking","PSL stands for:",["Public Sector","Priority Sector Lending","Primary Sector","Public Service"],1,"Priority Sector"),
    _q("q-bk-5","Banking","NOT public sector bank?",["SBI","PNB","HDFC Bank","BoB"],2,"HDFC private","Easy"),
    _q("q-bk-6","Banking","NEFT settles in:",["Real time","Half-hourly","End of day","T+1"],1,"Half-hourly"),
]
SCIENCE = [
    _q("q-sci-1","General Science","SI unit of current:",["Volt","Ampere","Ohm","Watt"],1,"Ampere","Easy"),
    _q("q-sci-2","General Science","Symbol of Sodium:",["S","So","Na","Sn"],2,"Natrium","Easy"),
    _q("q-sci-3","General Science","pH of neutral solution:",["0","7","10","14"],1,"pH 7","Easy"),
    _q("q-sci-4","General Science","Most abundant atmospheric gas?",["O2","CO2","N2","Argon"],2,"Nitrogen 78%","Easy"),
    _q("q-sci-5","General Science","F = ?",["m*v","m*a","m*d","E*t"],1,"F=ma","Easy"),
    _q("q-sci-6","General Science","DNA stands for:",["Deoxyribonucleic Acid","Diribonucleic","Dinitric","Deoxyribosic"],0,"","Easy"),
]



def _make_exam(eid, name, company, category, desc, sections, duration, total, difficulty, sources):
    questions = []
    counter = 0
    for src in sources:
        for q in src:
            counter += 1
            questions.append({**q, "id": f"{eid}-{counter}"})
            if len(questions) >= total: break
        if len(questions) >= total: break
    return {"id":eid,"name":name,"company":company,"category":category,"description":desc,
            "duration_min":duration,"total_questions":len(questions),"difficulty":difficulty,
            "sections":sections,"color":"","icon":"","questions":questions}

EXAMS = [
    _make_exam("tcs-nqt","TCS NQT","TCS","placement","TCS National Qualifier Test",["Quantitative","Logical Reasoning","Verbal English","Programming"],90,24,"Medium",[QUANT,LOGICAL,VERBAL,CODING_MCQ]),
    _make_exam("infosys-spp","Infosys SP/DSE","Infosys","placement","Infosys Specialist Programmer",["Quantitative","Logical Reasoning","Verbal English","Programming"],95,20,"Medium",[QUANT,LOGICAL,VERBAL,CODING_MCQ]),
    _make_exam("wipro-nlth","Wipro Elite NLTH","Wipro","placement","Wipro National Talent Hunt",["Quantitative","Verbal English","Logical Reasoning"],60,18,"Medium",[QUANT,VERBAL,LOGICAL]),
    _make_exam("capgemini-pi","Capgemini","Capgemini","placement","Capgemini assessment",["Quantitative","Verbal English","Programming"],60,18,"Hard",[QUANT,VERBAL,CODING_MCQ]),
    _make_exam("cognizant-genc","Cognizant GenC","Cognizant","placement","Cognizant GenC",["Quantitative","Logical Reasoning","Verbal English","Programming"],75,22,"Medium",[QUANT,LOGICAL,VERBAL,CODING_MCQ]),
    _make_exam("accenture-cog","Accenture Cognitive","Accenture","placement","Accenture cognitive+technical",["Quantitative","Logical Reasoning","Verbal English","Programming"],90,24,"Medium",[QUANT,LOGICAL,VERBAL,CODING_MCQ]),
    _make_exam("aptitude-mix","Quantitative Aptitude",None,"aptitude","Mixed aptitude",["Quantitative"],30,8,"Medium",[QUANT]),
    _make_exam("logical-mix","Logical Reasoning",None,"reasoning","Reasoning practice",["Logical Reasoning"],30,8,"Medium",[LOGICAL]),
    _make_exam("verbal-mix","Verbal English",None,"verbal","English practice",["Verbal English"],25,8,"Easy",[VERBAL]),
    _make_exam("coding-mcq","Coding & DSA MCQ",None,"coding","DSA+algorithms",["Programming"],30,8,"Medium",[CODING_MCQ]),
    _make_exam("ssc-cgl","SSC CGL Tier-1","SSC","government","Staff Selection Commission",["Quantitative","Logical Reasoning","Verbal English","General Knowledge"],60,24,"Medium",[QUANT,LOGICAL,VERBAL,GK_INDIA]),
    _make_exam("ibps-po","IBPS PO Prelims","IBPS","banking","Probationary Officer",["Verbal English","Logical Reasoning","Quantitative"],60,22,"Medium",[VERBAL,LOGICAL,QUANT]),
    _make_exam("sbi-po","SBI PO Prelims","SBI","banking","SBI PO prelims",["Verbal English","Quantitative","Logical Reasoning"],60,22,"Hard",[VERBAL,QUANT,LOGICAL]),
    _make_exam("rbi-grade-b","RBI Grade B","RBI","banking","RBI officer entry",["Banking","General Knowledge","Quantitative"],60,18,"Hard",[BANKING,GK_INDIA,QUANT]),
    _make_exam("rrb-ntpc","RRB NTPC","Railways","government","Railway NTPC",["General Knowledge","Quantitative","Logical Reasoning","General Science"],90,24,"Medium",[GK_INDIA,QUANT,LOGICAL,SCIENCE]),
    _make_exam("gate-cs","GATE CSE Mock","IISc/IITs","engineering","GATE Computer Science",["Programming","Quantitative","Logical Reasoning"],120,22,"Hard",[CODING_MCQ,QUANT,LOGICAL]),
    _make_exam("gk-india","GK & Current Affairs",None,"general","Indian GK",["General Knowledge"],25,8,"Medium",[GK_INDIA]),
    _make_exam("banking-awareness","Banking Awareness",None,"banking","Banking concepts",["Banking"],20,6,"Medium",[BANKING]),
    _make_exam("general-science","General Science",None,"general","Physics, Chemistry, Bio",["General Science"],20,6,"Easy",[SCIENCE]),
]

DEMO_USERS = [
    {"email":"priya.r@demo.app","name":"Priya R.","xp":2840,"streak_days":21,"plan":"pro"},
    {"email":"arjun.s@demo.app","name":"Arjun S.","xp":2610,"streak_days":18,"plan":"pro"},
    {"email":"mei.l@demo.app","name":"Mei L.","xp":2480,"streak_days":15,"plan":"pro"},
    {"email":"karan.p@demo.app","name":"Karan P.","xp":2210,"streak_days":12,"plan":"free"},
    {"email":"diego.m@demo.app","name":"Diego M.","xp":1980,"streak_days":9,"plan":"free"},
    {"email":"sara.k@demo.app","name":"Sara K.","xp":1850,"streak_days":7,"plan":"pro"},
    {"email":"ananya.b@demo.app","name":"Ananya B.","xp":1720,"streak_days":11,"plan":"pro"},
    {"email":"ravi.t@demo.app","name":"Ravi T.","xp":1640,"streak_days":6,"plan":"free"},
    {"email":"lin.c@demo.app","name":"Lin C.","xp":1530,"streak_days":5,"plan":"free"},
    {"email":"noor.a@demo.app","name":"Noor A.","xp":1410,"streak_days":8,"plan":"free"},
]


def seed_db():
    conn = get_db()
    # Questions
    for q in INTERVIEW_QUESTIONS:
        conn.execute("INSERT OR IGNORE INTO questions (id,round,text,difficulty,tags,expected) VALUES (?,?,?,?,?,?)",
                     (q["id"], q["round"], q["text"], q["difficulty"], json.dumps(q["tags"]), json.dumps(q["expected"])))
    # Exams
    for ex in EXAMS:
        conn.execute("INSERT OR IGNORE INTO exams (id,name,company,category,description,duration_min,total_questions,difficulty,sections,color,icon) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                     (ex["id"],ex["name"],ex["company"],ex["category"],ex["description"],ex["duration_min"],ex["total_questions"],ex["difficulty"],json.dumps(ex["sections"]),ex["color"],ex["icon"]))
        for q in ex["questions"]:
            conn.execute("INSERT OR IGNORE INTO exam_questions (id,exam_id,section,text,options,correct_index,explanation,difficulty) VALUES (?,?,?,?,?,?,?,?)",
                         (q["id"],ex["id"],q["section"],q["text"],json.dumps(q["options"]),q["correct_index"],q["explanation"],q["difficulty"]))
    # Demo users
    for u in DEMO_USERS:
        existing = conn.execute("SELECT id FROM users WHERE email=?", (u["email"],)).fetchone()
        if existing: continue
        conn.execute("INSERT INTO users (email,name,hashed_password,plan,xp,streak_days) VALUES (?,?,?,?,?,?)",
                     (u["email"], u["name"], hash_password("demo-password"), u["plan"], u["xp"], u["streak_days"]))
        uid = conn.execute("SELECT id FROM users WHERE email=?", (u["email"],)).fetchone()[0]
        rng = random.Random(u["email"])
        for _ in range(rng.randint(4, 8)):
            conn.execute("INSERT INTO sessions (user_id,type,role,score,duration_sec,breakdown,notes,created_at) VALUES (?,?,?,?,?,?,?,?)",
                         (uid, rng.choice(["HR","Behavioral","Technical","System Design"]),
                          rng.choice(["Software Engineer","Frontend Developer","Backend Developer"]),
                          rng.randint(60, 95), rng.randint(8, 30)*60, json.dumps({}), "[]",
                          (datetime.utcnow() - timedelta(days=rng.randint(0, 27))).isoformat()))
    # Owner
    owner = conn.execute("SELECT id FROM users WHERE email=?", (OWNER_EMAIL,)).fetchone()
    if owner:
        conn.execute("UPDATE users SET role='owner' WHERE email=?", (OWNER_EMAIL,))
    else:
        conn.execute("INSERT INTO users (email,name,hashed_password,role,plan,xp,streak_days) VALUES (?,?,?,?,?,?,?)",
                     (OWNER_EMAIL, OWNER_NAME, hash_password(OWNER_PASSWORD), "owner", "campus", 0, 0))
    conn.commit()
    conn.close()


# ══════════════════════════════════════════════════════════════════════════════
# HTTP REQUEST HANDLER
# ══════════════════════════════════════════════════════════════════════════════

class PrepMateHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass  # Suppress default logging for cleaner output

    def _send_json(self, data, status=200):
        body = json.dumps(data, default=str).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, html, status=200):
        body = html.encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(body)

    def _send_error(self, status, msg):
        self._send_json({"detail": msg}, status)

    def _get_body(self):
        length = int(self.headers.get("Content-Length", 0))
        if length == 0: return {}
        return json.loads(self.rfile.read(length))

    def _get_user_id(self) -> Optional[int]:
        auth = self.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            return decode_token(auth[7:])
        return None

    def _require_user(self):
        uid = self._get_user_id()
        if uid is None:
            self._send_error(401, "Not authenticated")
            return None
        return uid

    def _require_owner(self):
        uid = self._require_user()
        if uid is None: return None
        conn = get_db()
        user = conn.execute("SELECT role FROM users WHERE id=?", (uid,)).fetchone()
        conn.close()
        if not user or user["role"] != "owner":
            self._send_error(403, "Owner access only")
            return None
        return uid

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        params = parse_qs(parsed.query)

        if path == "/api/health":
            self._send_json({"ok": True, "name": "PrepMate AI"})
        elif path == "/api/auth/me":
            self._handle_me()
        elif path == "/api/questions":
            self._handle_get_questions(params)
        elif path == "/api/exams":
            self._handle_get_exams(params)
        elif path.startswith("/api/exams/") and path.endswith("/attempts"):
            self._handle_get_attempts(path)
        elif path.startswith("/api/exams/"):
            self._handle_get_exam(path)
        elif path == "/api/leaderboard":
            self._handle_leaderboard(params)
        elif path == "/api/dashboard/stats":
            self._handle_dashboard()
        elif path == "/api/analytics/me":
            self._handle_analytics()
        elif path == "/api/practice/next":
            self._handle_practice_next(params)
        elif path == "/api/practice/daily":
            self._handle_daily()
        elif path == "/api/practice/bookmarks":
            self._handle_get_bookmarks()
        elif path == "/api/sessions":
            self._handle_get_sessions()
        elif path == "/api/admin/overview":
            self._handle_admin_overview()
        elif path == "/api/admin/users":
            self._handle_admin_users()
        elif path == "/api/admin/recent-attempts":
            self._handle_admin_attempts()
        elif path.startswith("/api/"):
            self._send_error(404, "Not found")
        else:
            self._send_html(HTML_FRONTEND)

    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/api/auth/register":
            self._handle_register()
        elif path == "/api/auth/login":
            self._handle_login()
        elif path == "/api/score":
            self._handle_score()
        elif path == "/api/resume":
            self._handle_resume()
        elif path == "/api/sessions":
            self._handle_create_session()
        elif path.startswith("/api/exams/") and path.endswith("/submit"):
            self._handle_submit_exam(path)
        elif path == "/api/practice/answer":
            self._handle_practice_answer()
        elif path == "/api/practice/bookmarks":
            self._handle_add_bookmark()
        elif path.startswith("/api/admin/users/") and path.endswith("/promote"):
            self._handle_promote(path)
        elif path.startswith("/api/admin/users/") and path.endswith("/demote"):
            self._handle_demote(path)
        else:
            self._send_error(404, "Not found")

    def do_DELETE(self):
        path = urlparse(self.path).path
        if path.startswith("/api/practice/bookmarks/"):
            self._handle_delete_bookmark(path)
        elif path.startswith("/api/admin/users/"):
            self._handle_delete_user(path)
        else:
            self._send_error(404, "Not found")


    # ── AUTH ──
    def _handle_register(self):
        body = self._get_body()
        email, name, password = body.get("email",""), body.get("name",""), body.get("password","")
        if not email or not name or len(password) < 6:
            return self._send_error(400, "Email, name, password (6+ chars) required")
        conn = get_db()
        if conn.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone():
            conn.close(); return self._send_error(409, "Email already registered")
        conn.execute("INSERT INTO users (email,name,hashed_password,last_login_at) VALUES (?,?,?,?)",
                     (email, name, hash_password(password), datetime.utcnow().isoformat()))
        conn.commit()
        user = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        conn.close()
        self._send_json({"access_token": create_token(user["id"]), "token_type": "bearer",
                         "user": self._user_dict(user)}, 201)

    def _handle_login(self):
        body = self._get_body()
        email, password = body.get("email",""), body.get("password","")
        conn = get_db()
        user = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if not user or not verify_password(password, user["hashed_password"]):
            conn.close(); return self._send_error(401, "Invalid email or password")
        conn.execute("UPDATE users SET last_login_at=? WHERE id=?", (datetime.utcnow().isoformat(), user["id"]))
        conn.commit()
        user = conn.execute("SELECT * FROM users WHERE id=?", (user["id"],)).fetchone()
        conn.close()
        self._send_json({"access_token": create_token(user["id"]), "token_type": "bearer",
                         "user": self._user_dict(user)})

    def _handle_me(self):
        uid = self._require_user()
        if uid is None: return
        conn = get_db()
        user = conn.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        conn.close()
        if not user: return self._send_error(404, "User not found")
        self._send_json(self._user_dict(user))

    def _user_dict(self, row):
        return {"id":row["id"],"email":row["email"],"name":row["name"],"plan":row["plan"],
                "role":row["role"],"xp":row["xp"],"streak_days":row["streak_days"],
                "avatar_url":row["avatar_url"],"last_login_at":row["last_login_at"],"created_at":row["created_at"]}


    # ── QUESTIONS + SCORE + RESUME ──
    def _handle_get_questions(self, params):
        conn = get_db()
        sql = "SELECT * FROM questions WHERE 1=1"
        args = []
        if "round" in params: sql += " AND round=?"; args.append(params["round"][0])
        if "difficulty" in params: sql += " AND difficulty=?"; args.append(params["difficulty"][0])
        limit = int(params.get("limit", [20])[0])
        sql += f" LIMIT {min(limit, 100)}"
        rows = conn.execute(sql, args).fetchall()
        conn.close()
        self._send_json([{"id":r["id"],"round":r["round"],"text":r["text"],"difficulty":r["difficulty"],
                          "tags":json.loads(r["tags"]),"expected":json.loads(r["expected"])} for r in rows])

    def _handle_score(self):
        body = self._get_body()
        result = score_answer(body.get("answer",""), body.get("expected",[]), body.get("question",""))
        result["source"] = "local"
        self._send_json(result)

    def _handle_resume(self):
        body = self._get_body()
        text, target = body.get("text",""), body.get("target","Software Engineer")
        if len(text) < 30: return self._send_error(400, "At least 30 chars required")
        result = analyze_resume(text, target)
        result["source"] = "local"
        self._send_json(result)


    # ── SESSIONS ──
    def _handle_get_sessions(self):
        uid = self._require_user()
        if uid is None: return
        conn = get_db()
        rows = conn.execute("SELECT * FROM sessions WHERE user_id=? ORDER BY created_at DESC LIMIT 50", (uid,)).fetchall()
        conn.close()
        self._send_json([dict(r) for r in rows])

    def _handle_create_session(self):
        uid = self._require_user()
        if uid is None: return
        body = self._get_body()
        conn = get_db()
        conn.execute("INSERT INTO sessions (user_id,type,role,company,score,duration_sec,breakdown,notes) VALUES (?,?,?,?,?,?,?,?)",
                     (uid, body.get("type",""), body.get("role",""), body.get("company"),
                      body.get("score",0), body.get("duration_sec",0),
                      json.dumps(body.get("breakdown",{})), json.dumps(body.get("notes",[]))))
        xp_add = max(10, body.get("score",0) // 5)
        conn.execute("UPDATE users SET xp=xp+? WHERE id=?", (xp_add, uid))
        conn.commit()
        row = conn.execute("SELECT * FROM sessions WHERE user_id=? ORDER BY id DESC LIMIT 1", (uid,)).fetchone()
        conn.close()
        self._send_json(dict(row), 201)

    # ── EXAMS ──
    def _handle_get_exams(self, params):
        conn = get_db()
        sql = "SELECT * FROM exams"
        args = []
        if "category" in params: sql += " WHERE category=?"; args.append(params["category"][0])
        sql += " ORDER BY category, name"
        rows = conn.execute(sql, args).fetchall()
        conn.close()
        self._send_json([{**dict(r), "sections": json.loads(r["sections"])} for r in rows])

    def _handle_get_exam(self, path):
        exam_id = path.replace("/api/exams/", "")
        conn = get_db()
        exam = conn.execute("SELECT * FROM exams WHERE id=?", (exam_id,)).fetchone()
        if not exam: conn.close(); return self._send_error(404, "Exam not found")
        questions = conn.execute("SELECT id,section,text,options,difficulty FROM exam_questions WHERE exam_id=?", (exam_id,)).fetchall()
        conn.close()
        result = {**dict(exam), "sections": json.loads(exam["sections"]),
                  "questions": [{"id":q["id"],"section":q["section"],"text":q["text"],
                                 "options":json.loads(q["options"]),"difficulty":q["difficulty"]} for q in questions]}
        self._send_json(result)

    def _handle_submit_exam(self, path):
        exam_id = path.replace("/api/exams/", "").replace("/submit", "")
        body = self._get_body()
        uid = self._get_user_id()
        conn = get_db()
        exam = conn.execute("SELECT * FROM exams WHERE id=?", (exam_id,)).fetchone()
        if not exam: conn.close(); return self._send_error(404, "Exam not found")
        q_rows = conn.execute("SELECT * FROM exam_questions WHERE exam_id=?", (exam_id,)).fetchall()
        qmap = {q["id"]: q for q in q_rows}
        graded, correct, section_scores = [], 0, {}
        for ans in body.get("answers", []):
            q = qmap.get(ans["question_id"])
            if not q: continue
            is_correct = ans["picked"] == q["correct_index"]
            graded.append({"question_id":q["id"],"picked":ans["picked"],"correct_index":q["correct_index"],
                           "is_correct":is_correct,"explanation":q["explanation"],"section":q["section"]})
            bucket = section_scores.setdefault(q["section"], {"correct":0,"total":0})
            bucket["total"] += 1
            if is_correct: bucket["correct"] += 1; correct += 1
        total = len(qmap)
        if body.get("client_total"): total = body["client_total"]; correct = body.get("client_correct", correct)
        if body.get("client_section_scores"): section_scores = body["client_section_scores"]
        score = body.get("client_score") if body.get("client_score") is not None else (round(correct*100/total) if total else 0)
        accuracy = round(correct/total*100, 1) if total else 0
        attempt_id, created_at = None, None
        if uid:
            conn.execute("INSERT INTO exam_attempts (user_id,exam_id,score,correct,total,section_scores,duration_sec,answers) VALUES (?,?,?,?,?,?,?,?)",
                         (uid, exam_id, score, correct, total, json.dumps(section_scores), body.get("duration_sec",0), json.dumps(graded)))
            conn.execute("UPDATE users SET xp=xp+? WHERE id=?", (max(20, score//4), uid))
            conn.commit()
            row = conn.execute("SELECT id,created_at FROM exam_attempts WHERE user_id=? ORDER BY id DESC LIMIT 1",(uid,)).fetchone()
            attempt_id, created_at = row["id"], row["created_at"]
        conn.close()
        self._send_json({"attempt_id":attempt_id,"exam_id":exam_id,"score":score,"correct":correct,"total":total,
                         "accuracy":accuracy,"duration_sec":body.get("duration_sec",0),"section_scores":section_scores,
                         "graded":graded,"created_at":created_at})

    def _handle_get_attempts(self, path):
        uid = self._require_user()
        if uid is None: return
        exam_id = path.replace("/api/exams/","").replace("/attempts","")
        conn = get_db()
        rows = conn.execute("SELECT * FROM exam_attempts WHERE user_id=? AND exam_id=? ORDER BY created_at DESC LIMIT 20",(uid,exam_id)).fetchall()
        conn.close()
        self._send_json([{"id":r["id"],"score":r["score"],"correct":r["correct"],"total":r["total"],
                          "duration_sec":r["duration_sec"],"section_scores":json.loads(r["section_scores"]),
                          "created_at":r["created_at"]} for r in rows])


    # ── PRACTICE ──
    def _handle_practice_next(self, params):
        section = params.get("section", [None])[0]
        count = min(20, int(params.get("count", [8])[0]))
        conn = get_db()
        if section and section.lower() != "mixed":
            rows = conn.execute("SELECT * FROM exam_questions WHERE section LIKE ? ORDER BY RANDOM() LIMIT ?", (f"%{section}%", count)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM exam_questions ORDER BY RANDOM() LIMIT ?", (count,)).fetchall()
        conn.close()
        self._send_json({"questions":[{"id":q["id"],"exam_id":q["exam_id"],"section":q["section"],
                                       "text":q["text"],"options":json.loads(q["options"]),"difficulty":q["difficulty"]} for q in rows],
                         "weakest_section":None,"target_count":count})

    def _handle_practice_answer(self):
        body = self._get_body()
        qid, picked = body.get("question_id",""), body.get("picked",-1)
        conn = get_db()
        q = conn.execute("SELECT * FROM exam_questions WHERE id=?", (qid,)).fetchone()
        if not q: conn.close(); return self._send_error(404, "Question not found")
        is_correct = picked == q["correct_index"]
        uid = self._get_user_id()
        streak, xp = (1 if is_correct else 0), 0
        if uid:
            last = conn.execute("SELECT is_correct FROM practice_answers WHERE user_id=? ORDER BY created_at DESC LIMIT 40",(uid,)).fetchall()
            streak = 0
            for r in last:
                if r["is_correct"]: streak += 1
                else: break
            streak = streak + 1 if is_correct else 0
            conn.execute("INSERT INTO practice_answers (user_id,question_id,section,picked,is_correct,time_taken_ms,streak_at_answer) VALUES (?,?,?,?,?,?,?)",
                         (uid, qid, q["section"], picked, int(is_correct), body.get("time_taken_ms",0), streak))
            xp = 10 if is_correct else 1
            if is_correct and streak > 0 and streak % 5 == 0: xp += 15
            conn.execute("UPDATE users SET xp=xp+? WHERE id=?", (xp, uid))
            conn.commit()
        conn.close()
        self._send_json({"question_id":qid,"is_correct":is_correct,"correct_index":q["correct_index"],
                         "explanation":q["explanation"],"streak":streak,"xp_awarded":xp})

    def _handle_daily(self):
        conn = get_db()
        seed = int(datetime.utcnow().strftime("%Y%m%d"))
        sections = [r[0] for r in conn.execute("SELECT DISTINCT section FROM exam_questions").fetchall()]
        picks = []
        for i, sec in enumerate(sections[:5]):
            rows = conn.execute("SELECT * FROM exam_questions WHERE section=?", (sec,)).fetchall()
            if rows: picks.append(rows[(seed + i*31) % len(rows)])
        conn.close()
        self._send_json({"questions":[{"id":q["id"],"exam_id":q["exam_id"],"section":q["section"],
                                       "text":q["text"],"options":json.loads(q["options"]),"difficulty":q["difficulty"]} for q in picks[:5]],
                         "weakest_section":None,"target_count":5})

    def _handle_get_bookmarks(self):
        uid = self._require_user()
        if uid is None: return
        conn = get_db()
        rows = conn.execute("SELECT b.*, eq.text, eq.section, eq.options, eq.correct_index, eq.explanation FROM bookmarks b JOIN exam_questions eq ON b.question_id=eq.id WHERE b.user_id=? ORDER BY b.created_at DESC LIMIT 100",(uid,)).fetchall()
        conn.close()
        self._send_json([{"id":r["id"],"exam_id":r["exam_id"],"question_id":r["question_id"],"note":r["note"],
                          "created_at":r["created_at"],"text":r["text"],"section":r["section"],
                          "options":json.loads(r["options"]),"correct_index":r["correct_index"],"explanation":r["explanation"]} for r in rows])

    def _handle_add_bookmark(self):
        uid = self._require_user()
        if uid is None: return
        body = self._get_body()
        qid = body.get("question_id","")
        conn = get_db()
        q = conn.execute("SELECT exam_id FROM exam_questions WHERE id=?", (qid,)).fetchone()
        if not q: conn.close(); return self._send_error(404, "Question not found")
        conn.execute("INSERT OR REPLACE INTO bookmarks (user_id,exam_id,question_id,note) VALUES (?,?,?,?)",
                     (uid, q["exam_id"], qid, body.get("note","")))
        conn.commit(); conn.close()
        self._send_json({"ok": True}, 201)

    def _handle_delete_bookmark(self, path):
        uid = self._require_user()
        if uid is None: return
        bm_id = int(path.split("/")[-1])
        conn = get_db()
        conn.execute("DELETE FROM bookmarks WHERE id=? AND user_id=?", (bm_id, uid))
        conn.commit(); conn.close()
        self.send_response(204); self.end_headers()


    # ── LEADERBOARD + DASHBOARD + ANALYTICS ──
    def _handle_leaderboard(self, params):
        period = params.get("period", ["all"])[0]
        limit = min(100, int(params.get("limit", [20])[0]))
        conn = get_db()
        since_clause = ""
        if period == "week": since_clause = f"AND s.created_at >= datetime('now','-7 days')"
        elif period == "month": since_clause = f"AND s.created_at >= datetime('now','-30 days')"
        rows = conn.execute(f"""
            SELECT u.id, u.name, u.avatar_url, u.xp,
                   COALESCE((SELECT COUNT(*) FROM sessions s WHERE s.user_id=u.id {since_clause}),0) as sessions,
                   COALESCE((SELECT AVG(s.score) FROM sessions s WHERE s.user_id=u.id {since_clause}),0) as avg_score,
                   COALESCE((SELECT MAX(s.score) FROM sessions s WHERE s.user_id=u.id {since_clause}),0) as best_score
            FROM users u ORDER BY u.xp DESC LIMIT ?
        """, (limit,)).fetchall()
        conn.close()
        self._send_json([{"rank":i+1,"user_id":r["id"],"name":r["name"],"avatar_url":r["avatar_url"],
                          "xp":r["xp"],"sessions":r["sessions"],"avg_score":int(r["avg_score"]),"best_score":r["best_score"]}
                         for i, r in enumerate(rows)])

    def _handle_dashboard(self):
        uid = self._require_user()
        if uid is None: return
        conn = get_db()
        user = conn.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        total = conn.execute("SELECT COUNT(*) as c FROM sessions WHERE user_id=?", (uid,)).fetchone()["c"]
        week = conn.execute("SELECT COUNT(*) as c FROM sessions WHERE user_id=? AND created_at>=datetime('now','-7 days')", (uid,)).fetchone()["c"]
        avg = conn.execute("SELECT COALESCE(AVG(score),0) as a FROM sessions WHERE user_id=?", (uid,)).fetchone()["a"]
        by_round = conn.execute("SELECT type, AVG(score) as a FROM sessions WHERE user_id=? GROUP BY type", (uid,)).fetchall()
        trend = conn.execute("SELECT score FROM sessions WHERE user_id=? ORDER BY created_at DESC LIMIT 12", (uid,)).fetchall()
        recent = conn.execute("SELECT * FROM sessions WHERE user_id=? ORDER BY created_at DESC LIMIT 6", (uid,)).fetchall()
        conn.close()
        readiness = min(100, int(avg * 0.85 + min(user["streak_days"], 30) * 0.5))
        self._send_json({"readiness":readiness,"sessions_total":total,"sessions_week":week,
                         "avg_score":int(avg),"streak_days":user["streak_days"],
                         "by_round":{r["type"]:int(r["a"]) for r in by_round},
                         "score_trend":list(reversed([r["score"] for r in trend])),
                         "skill_radar":[{"label":"Communication","value":int(avg) or 70},{"label":"Technical","value":70},
                                        {"label":"Problem Solving","value":65},{"label":"Confidence","value":min(95,user["streak_days"]*3+60)}],
                         "recent":[dict(r) for r in recent]})

    def _handle_analytics(self):
        uid = self._require_user()
        if uid is None: return
        conn = get_db()
        rows = conn.execute("SELECT * FROM practice_answers WHERE user_id=? ORDER BY created_at DESC LIMIT 2000", (uid,)).fetchall()
        total = len(rows)
        correct_total = sum(1 for r in rows if r["is_correct"])
        overall = round((correct_total/total)*100, 1) if total else 0
        avg_time = int(sum(r["time_taken_ms"] for r in rows)/total) if total else 0
        bucket = {}
        for r in rows:
            b = bucket.setdefault(r["section"], {"answered":0,"correct":0,"time":0})
            b["answered"] += 1
            if r["is_correct"]: b["correct"] += 1
            b["time"] += r["time_taken_ms"]
        by_section = [{"section":s,"answered":v["answered"],"correct":v["correct"],
                       "accuracy":round(v["correct"]/v["answered"]*100,1) if v["answered"] else 0,
                       "avg_time_ms":int(v["time"]/v["answered"]) if v["answered"] else 0} for s,v in bucket.items()]
        by_section.sort(key=lambda x: x["accuracy"], reverse=True)
        strongest = by_section[0]["section"] if by_section else None
        weakest = by_section[-1]["section"] if by_section and by_section[-1]["answered"]>=3 else None
        total_attempts = conn.execute("SELECT COUNT(*) as c FROM exam_attempts WHERE user_id=?",(uid,)).fetchone()["c"]
        user = conn.execute("SELECT streak_days FROM users WHERE id=?",(uid,)).fetchone()
        conn.close()
        self._send_json({"total_practice_answers":total,"total_exam_attempts":total_attempts,
                         "overall_accuracy":overall,"avg_time_ms":avg_time,"streak_days":user["streak_days"],
                         "by_section":by_section,"strongest_section":strongest,"weakest_section":weakest,
                         "heatmap":[],"time_of_day":[],"recommended_exam_id":None,"recommended_reason":"Try a mixed exam."})


    # ── ADMIN ──
    def _handle_admin_overview(self):
        uid = self._require_owner()
        if uid is None: return
        conn = get_db()
        result = {"owner":{"name":OWNER_NAME,"email":OWNER_EMAIL},
                  "totals":{"users":conn.execute("SELECT COUNT(*) as c FROM users").fetchone()["c"],
                            "exam_attempts":conn.execute("SELECT COUNT(*) as c FROM exam_attempts").fetchone()["c"],
                            "interview_sessions":conn.execute("SELECT COUNT(*) as c FROM sessions").fetchone()["c"],
                            "practice_answers":conn.execute("SELECT COUNT(*) as c FROM practice_answers").fetchone()["c"],
                            "exams":conn.execute("SELECT COUNT(*) as c FROM exams").fetchone()["c"]},
                  "this_week":{"new_users":conn.execute("SELECT COUNT(*) as c FROM users WHERE created_at>=datetime('now','-7 days')").fetchone()["c"],
                               "exam_attempts":conn.execute("SELECT COUNT(*) as c FROM exam_attempts WHERE created_at>=datetime('now','-7 days')").fetchone()["c"]}}
        conn.close()
        self._send_json(result)

    def _handle_admin_users(self):
        uid = self._require_owner()
        if uid is None: return
        conn = get_db()
        rows = conn.execute("SELECT * FROM users ORDER BY created_at DESC LIMIT 500").fetchall()
        conn.close()
        self._send_json([self._user_dict(r) for r in rows])

    def _handle_admin_attempts(self):
        uid = self._require_owner()
        if uid is None: return
        conn = get_db()
        rows = conn.execute("""SELECT ea.*, u.name as user_name, e.name as exam_name
            FROM exam_attempts ea JOIN users u ON ea.user_id=u.id JOIN exams e ON ea.exam_id=e.id
            ORDER BY ea.created_at DESC LIMIT 40""").fetchall()
        conn.close()
        self._send_json([{"id":r["id"],"user_name":r["user_name"],"exam_name":r["exam_name"],
                          "score":r["score"],"correct":r["correct"],"total":r["total"],"created_at":r["created_at"]} for r in rows])

    def _handle_promote(self, path):
        uid = self._require_owner()
        if uid is None: return
        user_id = int(path.split("/")[-2])
        conn = get_db()
        conn.execute("UPDATE users SET role='admin' WHERE id=? AND role!='owner'", (user_id,))
        conn.commit()
        user = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        conn.close()
        if not user: return self._send_error(404, "User not found")
        self._send_json(self._user_dict(user))

    def _handle_demote(self, path):
        uid = self._require_owner()
        if uid is None: return
        user_id = int(path.split("/")[-2])
        conn = get_db()
        conn.execute("UPDATE users SET role='user' WHERE id=? AND role!='owner'", (user_id,))
        conn.commit()
        user = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        conn.close()
        if not user: return self._send_error(404, "User not found")
        self._send_json(self._user_dict(user))

    def _handle_delete_user(self, path):
        uid = self._require_owner()
        if uid is None: return
        user_id = int(path.split("/")[-1])
        conn = get_db()
        user = conn.execute("SELECT role FROM users WHERE id=?", (user_id,)).fetchone()
        if not user: conn.close(); return self._send_error(404, "User not found")
        if user["role"] == "owner": conn.close(); return self._send_error(400, "Cannot delete owner")
        conn.execute("DELETE FROM users WHERE id=?", (user_id,))
        conn.commit(); conn.close()
        self.send_response(204); self.end_headers()


# ══════════════════════════════════════════════════════════════════════════════
# EMBEDDED FRONTEND HTML
# ══════════════════════════════════════════════════════════════════════════════

HTML_FRONTEND = """<!DOCTYPE html>
<html lang="en"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0">
<title>PrepMate AI - Interview & Exam Prep</title>
<script src="https://cdn.tailwindcss.com"></script>
<style>
body{background:#090b10;color:#fff;font-family:system-ui,sans-serif}
.glass{background:rgba(255,255,255,.03);border:1px solid rgba(255,255,255,.08);border-radius:1rem;padding:1.5rem}
.btn-primary{display:inline-flex;align-items:center;gap:.5rem;padding:.6rem 1.4rem;background:linear-gradient(135deg,#3b82f6,#8b5cf6);border-radius:.75rem;font-weight:500;font-size:.875rem;cursor:pointer;border:none;color:#fff;transition:all .2s}
.btn-primary:hover{transform:translateY(-1px);box-shadow:0 4px 20px rgba(59,130,246,.4)}
.btn-ghost{display:inline-flex;align-items:center;gap:.5rem;padding:.6rem 1.4rem;border:1px solid rgba(255,255,255,.15);border-radius:.75rem;font-size:.875rem;color:rgba(255,255,255,.8);cursor:pointer;background:transparent;transition:all .2s}
.btn-ghost:hover{border-color:rgba(255,255,255,.3)}
.tab-btn{padding:.4rem .9rem;border-radius:.4rem;font-size:.8rem;cursor:pointer;border:none;background:transparent;color:rgba(255,255,255,.6);transition:all .15s}
.tab-btn.active{background:rgba(59,130,246,.2);color:#93c5fd}
.card{background:rgba(255,255,255,.03);border:1px solid rgba(255,255,255,.08);border-radius:1rem;padding:1.25rem;transition:all .2s}
.card:hover{border-color:rgba(255,255,255,.15)}
.text-gradient{background:linear-gradient(135deg,#60a5fa,#a78bfa);-webkit-background-clip:text;-webkit-text-fill-color:transparent;background-clip:text}
.fade-in{animation:fadeIn .3s ease}
@keyframes fadeIn{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
input,textarea{background:rgba(255,255,255,.05);border:1px solid rgba(255,255,255,.12);border-radius:.5rem;padding:.6rem .8rem;color:#fff;width:100%;font-size:.875rem;outline:none}
input:focus,textarea:focus{border-color:#3b82f6}
.option-btn{display:block;width:100%;text-align:left;padding:.75rem 1rem;border:1px solid rgba(255,255,255,.1);border-radius:.75rem;margin-bottom:.5rem;cursor:pointer;background:transparent;color:rgba(255,255,255,.85);transition:all .15s;font-size:.875rem}
.option-btn:hover{border-color:rgba(59,130,246,.5);background:rgba(59,130,246,.08)}
.option-btn.correct{border-color:#22c55e;background:rgba(34,197,94,.12);color:#22c55e}
.option-btn.wrong{border-color:#ef4444;background:rgba(239,68,68,.1);color:#ef4444}
.option-btn.selected{border-color:#3b82f6;background:rgba(59,130,246,.15)}
nav a{color:rgba(255,255,255,.7);text-decoration:none;font-size:.8rem;padding:.35rem .7rem;border-radius:.4rem;transition:all .15s}
nav a:hover,nav a.active{color:#fff;background:rgba(255,255,255,.08)}
.hidden{display:none!important}
.toast{position:fixed;top:1rem;right:1rem;padding:.65rem 1.1rem;border-radius:.65rem;font-size:.8rem;z-index:9999;animation:fadeIn .3s}
</style>
</head><body class="min-h-screen">
<header class="sticky top-0 z-50 border-b border-white/5" style="background:rgba(9,11,16,.9);backdrop-filter:blur(12px)">
<div class="max-w-6xl mx-auto px-4 py-3 flex items-center justify-between">
  <div class="flex items-center gap-2 cursor-pointer" onclick="nav('home')">
    <div style="width:30px;height:30px;border-radius:7px;background:linear-gradient(135deg,#3b82f6,#8b5cf6);display:grid;place-items:center;font-weight:700;font-size:13px">P</div>
    <span class="font-semibold text-sm">PrepMate</span>
  </div>
  <nav class="flex items-center gap-1" id="nav-links">
    <a href="#" onclick="return nav('home')" data-p="home">Home</a>
    <a href="#" onclick="return nav('exams')" data-p="exams">Exams</a>
    <a href="#" onclick="return nav('practice')" data-p="practice">Practice</a>
    <a href="#" onclick="return nav('leaderboard')" data-p="leaderboard">Leaderboard</a>
    <a href="#" onclick="return nav('interview')" data-p="interview">Interview</a>
    <a href="#" onclick="return nav('resume')" data-p="resume">Resume</a>
  </nav>
  <div id="auth-area"><button class="btn-ghost text-xs" onclick="nav('login')">Sign In</button></div>
</div></header>
<main class="max-w-6xl mx-auto px-4 py-8" id="app"></main>
<div id="toast" class="toast hidden" style="background:rgba(34,197,94,.9)"></div>
"""


HTML_FRONTEND += """<script>
let token=localStorage.getItem('pm_token')||'',currentUser=null;
async function api(path,opts={}){
  const h={'Content-Type':'application/json'};
  if(token)h['Authorization']='Bearer '+token;
  const r=await fetch(path,{...opts,headers:h});
  if(r.status===204)return null;
  const d=await r.json();if(!r.ok)throw new Error(d.detail||'Error');return d;
}
function toast(msg,type='ok'){const t=document.getElementById('toast');t.textContent=msg;t.style.background=type==='error'?'rgba(239,68,68,.9)':'rgba(34,197,94,.9)';t.classList.remove('hidden');setTimeout(()=>t.classList.add('hidden'),3000)}
function nav(p,d=null){document.querySelectorAll('#nav-links a').forEach(a=>a.classList.toggle('active',a.dataset.p===p));render(p,d);scrollTo(0,0);return false}
async function checkAuth(){if(!token){updAuth();return}try{currentUser=await api('/api/auth/me');updAuth()}catch(e){token='';localStorage.removeItem('pm_token');currentUser=null;updAuth()}}
function updAuth(){const a=document.getElementById('auth-area');if(currentUser)a.innerHTML='<span class="text-xs text-white/60">'+currentUser.name+'</span> <span class="text-xs px-2 py-0.5 rounded-full" style="background:rgba(59,130,246,.2);color:#93c5fd">'+currentUser.xp+' XP</span> <button class="btn-ghost text-xs" onclick="logout()">Logout</button>';else a.innerHTML='<button class="btn-ghost text-xs" onclick="nav(\\'login\\')">Sign In</button> <button class="btn-primary text-xs" onclick="nav(\\'signup\\')">Sign Up</button>'}
function logout(){token='';localStorage.removeItem('pm_token');currentUser=null;updAuth();nav('home')}

function render(p,d){const el=document.getElementById('app');switch(p){
case'home':el.innerHTML=pgHome();break;case'login':el.innerHTML=pgAuth('login');break;case'signup':el.innerHTML=pgAuth('signup');break;
case'exams':pgExams(el);break;case'exam-detail':pgExamDetail(el,d);break;case'exam-result':el.innerHTML=pgExamResult(d);break;
case'practice':pgPractice(el);break;case'leaderboard':pgLeaderboard(el);break;
case'interview':el.innerHTML=pgInterview();break;case'resume':el.innerHTML=pgResume();break;
default:el.innerHTML=pgHome()}}

function pgHome(){return '<div class="fade-in text-center py-16"><h1 class="text-4xl sm:text-5xl font-semibold"><span class="text-gradient">Ace every interview</span><br><span style="color:rgba(255,255,255,.9)">with an AI that talks back.</span></h1><p class="mt-4 max-w-2xl mx-auto text-white/60">Practice with AI interviews, crack TCS NQT, Infosys, IBPS, SSC, GATE + 19 exams. Adaptive practice, real-time scoring.</p><div class="mt-8 flex flex-wrap justify-center gap-3"><button class="btn-primary" onclick="nav(\\'interview\\')">&#9654; Start Interview</button><button class="btn-ghost" onclick="nav(\\'exams\\')">&#128218; Exams</button><button class="btn-ghost" onclick="nav(\\'practice\\')">&#129504; Practice</button></div></div><div class="grid grid-cols-2 sm:grid-cols-4 gap-4 mt-6"><div class="card text-center"><div class="text-2xl font-semibold text-gradient">19</div><div class="text-xs text-white/50">Exams</div></div><div class="card text-center"><div class="text-2xl font-semibold text-gradient">200+</div><div class="text-xs text-white/50">MCQs</div></div><div class="card text-center"><div class="text-2xl font-semibold text-gradient">18</div><div class="text-xs text-white/50">Interview Qs</div></div><div class="card text-center"><div class="text-2xl font-semibold text-gradient">AI</div><div class="text-xs text-white/50">Scoring</div></div></div>'}
</script>
"""


HTML_FRONTEND += """<script>
function pgAuth(mode){const isL=mode==='login';return '<div class="fade-in max-w-md mx-auto mt-10"><div class="glass"><h2 class="text-xl font-semibold text-center mb-6">'+(isL?'Sign In':'Create Account')+'</h2><form onsubmit="doAuth(event,\\''+mode+'\\')">'+(!isL?'<input id="a-name" placeholder="Full Name" class="mb-3" required>':'')+'<input id="a-email" type="email" placeholder="Email" class="mb-3" required><input id="a-pass" type="password" placeholder="Password" class="mb-4" required minlength="6"><button type="submit" class="btn-primary w-full justify-center">'+(isL?'Sign In':'Create Account')+'</button></form><p class="text-center mt-4 text-sm text-white/50">'+(isL?'No account? <a href="#" class="text-blue-400" onclick="nav(\\'signup\\')">Sign Up</a>':'Have account? <a href="#" class="text-blue-400" onclick="nav(\\'login\\')">Sign In</a>')+'</p></div></div>'}
async function doAuth(e,mode){e.preventDefault();const email=document.getElementById('a-email').value,pw=document.getElementById('a-pass').value,name=mode==='signup'?document.getElementById('a-name').value:undefined;try{const d=await api(mode==='login'?'/api/auth/login':'/api/auth/register',{method:'POST',body:JSON.stringify(mode==='login'?{email,password:pw}:{email,password:pw,name})});token=d.access_token;localStorage.setItem('pm_token',token);currentUser=d.user;updAuth();toast(mode==='login'?'Welcome back!':'Account created!');nav('home')}catch(err){toast(err.message,'error')}}

async function pgExams(el){el.innerHTML='<div class="fade-in"><h2 class="text-2xl font-semibold text-gradient mb-4">Competitive Exams</h2><p class="text-white/50">Loading...</p></div>';try{const exams=await api('/api/exams');const cats=[...new Set(exams.map(e=>e.category))];let h='<div class="fade-in"><h2 class="text-2xl font-semibold text-gradient mb-2">Competitive Exams</h2><p class="text-white/50 mb-4">19 timed mocks: placements, banking, government, engineering</p><div class="flex flex-wrap gap-2 mb-5"><button class="tab-btn active" onclick="filt(this,\\'all\\')">All</button>';cats.forEach(c=>{h+='<button class="tab-btn" onclick="filt(this,\\''+c+'\\')">'+c[0].toUpperCase()+c.slice(1)+'</button>'});h+='</div><div class="grid sm:grid-cols-2 lg:grid-cols-3 gap-4" id="eg">';exams.forEach(e=>{h+='<div class="card cursor-pointer ec" data-c="'+e.category+'" onclick="nav(\\'exam-detail\\',\\''+e.id+'\\')"><div class="text-xs text-white/45 uppercase mb-1">'+(e.company||e.category)+'</div><h3 class="font-medium">'+e.name+'</h3><p class="text-sm text-white/50 mt-1">'+e.description+'</p><div class="flex gap-3 mt-2 text-xs text-white/40"><span>'+e.duration_min+'min</span><span>'+e.total_questions+'Q</span><span>'+e.difficulty+'</span></div></div>'});h+='</div></div>';el.innerHTML=h}catch(err){el.innerHTML='<p class="text-red-400">'+err.message+'</p>'}}
function filt(btn,cat){document.querySelectorAll('.tab-btn').forEach(b=>b.classList.remove('active'));btn.classList.add('active');document.querySelectorAll('.ec').forEach(c=>c.classList.toggle('hidden',cat!=='all'&&c.dataset.c!==cat))}

let ED=null,EA={},CQ=0,ES=0;
async function pgExamDetail(el,eid){el.innerHTML='<p class="text-white/50">Loading...</p>';try{ED=await api('/api/exams/'+eid);EA={};CQ=0;ES=Date.now();showQ(el)}catch(e){el.innerHTML='<p class="text-red-400">'+e.message+'</p>'}}
function showQ(el){if(!el)el=document.getElementById('app');const q=ED.questions[CQ],tot=ED.questions.length;let h='<div class="fade-in"><div class="flex justify-between mb-3"><div><span class="text-xs text-white/40">'+ED.name+'</span><h2 class="text-lg font-medium">Q '+(CQ+1)+'/'+tot+'</h2></div><span class="text-xs text-white/40">'+Math.round((Date.now()-ES)/1000)+'s</span></div><div class="glass mb-4"><p>'+q.text+'</p></div><div id="opts">';q.options.forEach((o,i)=>{h+='<button class="option-btn'+(EA[q.id]===i?' selected':'')+'" onclick="pick(\\''+q.id+'\\','+i+')">'+String.fromCharCode(65+i)+'. '+o+'</button>'});h+='</div><div class="flex justify-between mt-5"><button class="btn-ghost" onclick="CQ>0&&(CQ--,showQ())" '+(CQ===0?'disabled style="opacity:.4"':'')+'>Prev</button><span class="text-xs text-white/40">'+Object.keys(EA).length+'/'+tot+'</span>';h+=CQ<tot-1?'<button class="btn-primary" onclick="CQ++;showQ()">Next</button>':'<button class="btn-primary" onclick="submitExam()">Submit</button>';h+='</div></div>';el.innerHTML=h}
function pick(qid,i){EA[qid]=i;showQ()}
async function submitExam(){const dur=Math.round((Date.now()-ES)/1000);const ans=ED.questions.map(q=>({question_id:q.id,picked:EA[q.id]??-1,time_taken:0}));try{const r=await api('/api/exams/'+ED.id+'/submit',{method:'POST',body:JSON.stringify({answers:ans,duration_sec:dur})});nav('exam-result',r)}catch(e){toast(e.message,'error')}}
function pgExamResult(d){if(!d)return'<p>No data</p>';let s='';if(d.section_scores)Object.entries(d.section_scores).forEach(([k,v])=>{s+='<div class="flex justify-between text-sm py-1 border-b border-white/5"><span class="text-white/70">'+k+'</span><span>'+v.correct+'/'+v.total+'</span></div>'});return '<div class="fade-in max-w-lg mx-auto text-center"><div class="glass mb-4"><h2 class="text-2xl font-semibold text-gradient mb-2">Exam Complete!</h2><div class="text-5xl font-bold text-gradient mt-3">'+d.score+'%</div><p class="text-white/50 mt-2">'+d.correct+'/'+d.total+' correct</p></div>'+(s?'<div class="glass text-left mb-4"><h3 class="font-medium mb-2">Sections</h3>'+s+'</div>':'')+'<button class="btn-primary" onclick="nav(\\'exams\\')">Try Another</button></div>'}
</script>
"""


HTML_FRONTEND += """<script>
let PQ=[],PI=0,PS=0;
async function pgPractice(el){el.innerHTML='<p class="text-white/50 fade-in">Loading...</p>';try{const d=await api('/api/practice/next?count=8');PQ=d.questions;PI=0;PS=0;showPQ(el)}catch(e){el.innerHTML='<p class="text-red-400">'+e.message+'</p>'}}
function showPQ(el){if(!el)el=document.getElementById('app');if(PI>=PQ.length){el.innerHTML='<div class="fade-in text-center py-12"><h2 class="text-2xl font-semibold text-gradient">Done!</h2><p class="mt-2 text-white/60">Answered '+PQ.length+' questions. Streak: '+PS+'</p><button class="btn-primary mt-4" onclick="pgPractice(document.getElementById(\\'app\\'))">More</button></div>';return}const q=PQ[PI];let h='<div class="fade-in"><div class="flex justify-between mb-3"><h2 class="text-lg font-medium text-gradient">Practice</h2><div class="flex gap-3"><span class="text-xs text-white/40">'+(PI+1)+'/'+PQ.length+'</span><span class="text-xs px-2 py-0.5 rounded-full" style="background:rgba(34,197,94,.15);color:#22c55e">&#128293; '+PS+'</span></div></div><div class="text-xs text-white/40 mb-2">'+q.section+' &bull; '+q.difficulty+'</div><div class="glass mb-4"><p>'+q.text+'</p></div><div id="popts">';q.options.forEach((o,i)=>{h+='<button class="option-btn" onclick="doPractice(\\''+q.id+'\\','+i+',this)">'+String.fromCharCode(65+i)+'. '+o+'</button>'});h+='</div><div id="pfb"></div></div>';el.innerHTML=h}
async function doPractice(qid,picked,btn){document.querySelectorAll('#popts .option-btn').forEach(b=>b.disabled=true);btn.classList.add('selected');try{const r=await api('/api/practice/answer',{method:'POST',body:JSON.stringify({question_id:qid,picked,time_taken_ms:5000})});PS=r.streak;document.querySelectorAll('#popts .option-btn').forEach((b,i)=>{if(i===r.correct_index)b.classList.add('correct');else if(i===picked&&!r.is_correct)b.classList.add('wrong')});let f='<div class="glass mt-4 text-sm">'+(r.is_correct?'<p class="text-green-400 font-medium">&#9989; Correct!</p>':'<p class="text-red-400 font-medium">&#10060; Wrong</p>');if(r.explanation)f+='<p class="text-white/60 mt-1">'+r.explanation+'</p>';if(r.xp_awarded)f+='<p class="text-blue-400 mt-1">+'+r.xp_awarded+' XP</p>';f+='</div><button class="btn-primary mt-4" onclick="PI++;showPQ()">Next &#8594;</button>';document.getElementById('pfb').innerHTML=f}catch(e){toast(e.message,'error')}}

async function pgLeaderboard(el){el.innerHTML='<p class="text-white/50 fade-in">Loading...</p>';try{const rows=await api('/api/leaderboard?limit=20');let h='<div class="fade-in"><h2 class="text-2xl font-semibold text-gradient mb-4">Leaderboard</h2><div class="glass overflow-auto"><table class="w-full text-sm"><thead><tr class="text-xs text-white/40 uppercase text-left"><th class="p-3">#</th><th class="p-3">Name</th><th class="p-3">XP</th><th class="p-3">Sessions</th><th class="p-3">Best</th></tr></thead><tbody>';rows.forEach(r=>{const m=r.rank===1?'&#129351;':r.rank===2?'&#129352;':r.rank===3?'&#129353;':'';h+='<tr class="border-t border-white/5"><td class="p-3">'+(m||r.rank)+'</td><td class="p-3 font-medium">'+r.name+'</td><td class="p-3 text-blue-400">'+r.xp+'</td><td class="p-3 text-white/60">'+r.sessions+'</td><td class="p-3 text-white/60">'+r.best_score+'</td></tr>'});h+='</tbody></table></div></div>';el.innerHTML=h}catch(e){el.innerHTML='<p class="text-red-400">'+e.message+'</p>'}}

function pgInterview(){return '<div class="fade-in max-w-2xl mx-auto"><div class="text-center mb-8"><h2 class="text-2xl font-semibold text-gradient">AI Interview</h2><p class="text-white/55 mt-2">Pick a round to practice with AI-scored questions.</p></div><div class="grid grid-cols-2 sm:grid-cols-3 gap-3">'+['HR','Behavioral','Technical','System Design','Coding'].map(r=>'<button class="card text-center cursor-pointer" onclick="startIV(\\''+r+'\\')"><div class="font-medium">'+r+'</div><div class="text-xs text-white/40 mt-1">4 questions</div></button>').join('')+'</div></div>'}
let IQ=[],II=0,IR=[];
async function startIV(round){const el=document.getElementById('app');el.innerHTML='<p class="text-white/50">Loading...</p>';try{IQ=await api('/api/questions?round='+round+'&limit=4');II=0;IR=[];showIQ(el)}catch(e){el.innerHTML='<p class="text-red-400">'+e.message+'</p>'}}
function showIQ(el){if(!el)el=document.getElementById('app');if(II>=IQ.length){const avg=IR.length?Math.round(IR.reduce((s,r)=>s+r.overall,0)/IR.length):0;el.innerHTML='<div class="fade-in text-center"><h2 class="text-2xl font-semibold text-gradient">Complete!</h2><div class="text-4xl font-bold text-gradient mt-4">'+avg+'/100</div><button class="btn-primary mt-6" onclick="nav(\\'interview\\')">Try Another</button></div>';return}const q=IQ[II];el.innerHTML='<div class="fade-in max-w-2xl mx-auto"><div class="flex justify-between mb-2"><span class="text-xs text-white/40">'+q.round+' &bull; '+q.difficulty+'</span><span class="text-xs text-white/40">'+(II+1)+'/'+IQ.length+'</span></div><div class="glass mb-4"><p class="text-lg">'+q.text+'</p></div><textarea id="iv-ans" rows="5" placeholder="Type your answer..." class="mb-3"></textarea><button class="btn-primary" onclick="scoreIV()">Submit & Score</button><div id="iv-fb"></div></div>'}
async function scoreIV(){const q=IQ[II],ans=document.getElementById('iv-ans').value;if(!ans.trim()){toast('Type an answer','error');return}try{const r=await api('/api/score',{method:'POST',body:JSON.stringify({question:q.text,answer:ans,expected:q.expected||[]})});IR.push(r);document.getElementById('iv-fb').innerHTML='<div class="glass mt-4"><div class="text-2xl font-bold text-gradient">'+r.overall+'/100</div><div class="grid grid-cols-3 gap-2 mt-3 text-sm"><div><span class="text-white/40">Clarity</span><br>'+r.clarity+'</div><div><span class="text-white/40">Relevance</span><br>'+r.relevance+'</div><div><span class="text-white/40">Depth</span><br>'+r.depth+'</div></div><ul class="mt-3 text-sm text-white/60">'+r.notes.map(n=>'<li>&#8226; '+n+'</li>').join('')+'</ul><button class="btn-primary mt-4" onclick="II++;showIQ()">Next &#8594;</button></div>'}catch(e){toast(e.message,'error')}}
</script>
"""


HTML_FRONTEND += """<script>
function pgResume(){return '<div class="fade-in max-w-2xl mx-auto"><h2 class="text-2xl font-semibold text-gradient mb-2">Resume Analyzer</h2><p class="text-white/55 mb-4">Paste resume text for AI ATS scoring.</p><div class="glass"><input id="r-target" placeholder="Target Role" class="mb-3" value="Software Engineer"><textarea id="r-text" rows="8" placeholder="Paste resume (min 30 chars)..." class="mb-3"></textarea><button class="btn-primary" onclick="doResume()">Analyze</button></div><div id="r-result" class="mt-4"></div></div>'}
async function doResume(){const text=document.getElementById('r-text').value,target=document.getElementById('r-target').value;if(text.length<30){toast('Need 30+ chars','error');return}try{const r=await api('/api/resume',{method:'POST',body:JSON.stringify({text,target})});document.getElementById('r-result').innerHTML='<div class="glass fade-in"><div class="text-3xl font-bold text-gradient mb-2">'+r.overall+'/100</div><div class="grid grid-cols-4 gap-2 mb-3 text-sm"><div class="card text-center"><div class="font-semibold">'+r.ats+'</div><div class="text-xs text-white/40">ATS</div></div><div class="card text-center"><div class="font-semibold">'+r.impact+'</div><div class="text-xs text-white/40">Impact</div></div><div class="card text-center"><div class="font-semibold">'+r.clarity+'</div><div class="text-xs text-white/40">Clarity</div></div><div class="card text-center"><div class="font-semibold">'+r.keywords+'</div><div class="text-xs text-white/40">Keywords</div></div></div><p class="text-sm text-white/60 mb-3">'+r.summary+'</p><h4 class="text-sm font-medium mb-1">Skills Found</h4><div class="flex flex-wrap gap-1 mb-3">'+r.detected_skills.map(s=>'<span class="text-xs px-2 py-0.5 rounded-full" style="background:rgba(59,130,246,.15);color:#93c5fd">'+s+'</span>').join('')+'</div><h4 class="text-sm font-medium mb-1">Missing</h4><div class="flex flex-wrap gap-1 mb-3">'+r.missing_keywords.map(s=>'<span class="text-xs px-2 py-0.5 rounded-full" style="background:rgba(239,68,68,.12);color:#f87171">'+s+'</span>').join('')+'</div></div>'}catch(e){toast(e.message,'error')}}

checkAuth().then(()=>nav('home'));
</script></body></html>"""


# ══════════════════════════════════════════════════════════════════════════════
# MAIN ENTRY POINT
# ══════════════════════════════════════════════════════════════════════════════

def main():
    # Fix: hmac.new -> hmac.new is wrong, Python uses hmac.new? No, it's hmac.new
    # Actually Python stdlib uses hmac.new() — let's verify our JWT functions work
    print(f"""
╔══════════════════════════════════════════════════════════════╗
║  PrepMate AI — All-in-One App (Zero Dependencies!)           ║
║  Built & owned by NAGESH JUMANAL                             ║
╠══════════════════════════════════════════════════════════════╣
║  Frontend + API:  http://localhost:{APP_PORT}                      ║
║  Database:        SQLite ({DATABASE_FILE})                    ║
║  Python:          {sys.version.split()[0]}                                    ║
║                                                              ║
║  Owner login:     {OWNER_EMAIL}              ║
║  Owner password:  {OWNER_PASSWORD}                        ║
╚══════════════════════════════════════════════════════════════╝
""")
    # Initialize DB and seed
    init_db()
    seed_db()
    print(f"[ok] Database seeded. Starting server on port {APP_PORT}...")

    server = HTTPServer(("0.0.0.0", APP_PORT), PrepMateHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[shutdown] Server stopped.")
        server.shutdown()


if __name__ == "__main__":
    main()
