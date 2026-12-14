import os, re, uuid
from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import FastAPI, HTTPException, Depends, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, EmailStr
from pymongo import MongoClient, DESCENDING
from pymongo.errors import DuplicateKeyError
from passlib.context import CryptContext
import jwt
import requests

APP_NAME = "CivicBridge API"
MONGO_URI = os.getenv("MONGO_URI", "")
DB_NAME = os.getenv("DB_NAME", "civicbridge")
JWT_SECRET = os.getenv("JWT_SECRET", "CHANGE_THIS_SECRET_BEFORE_DEPLOYMENT")
JWT_ALGORITHM = "HS256"
TOKEN_HOURS = int(os.getenv("TOKEN_HOURS", "24"))
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
FRONTEND_ORIGIN = os.getenv("FRONTEND_ORIGIN", "*")
pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")

app = FastAPI(title=APP_NAME, version="1.0.0", description="CivicBridge societal challenge collaboration API")
origins = [x.strip() for x in FRONTEND_ORIGIN.split(",") if x.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins or ["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000) if MONGO_URI else None
db = client[DB_NAME] if client is not None else None
users = db["users"] if db is not None else None
challenges = db["challenges"] if db is not None else None
comments = db["comments"] if db is not None else None
votes = db["votes"] if db is not None else None

CATEGORIES = ["Education","Healthcare","Environment","Transport","Public Safety","Accessibility","Water & Sanitation","Employment","Other"]
URGENCIES = ["Low","Medium","High","Critical"]
STATUSES = ["Open","In Progress","Resolved","Closed"]

@app.on_event("startup")
def indexes():
    if db is not None:
        users.create_index("email", unique=True)
        challenges.create_index([("created_at", DESCENDING)])
        comments.create_index([("challenge_id", 1), ("created_at", 1)])
        votes.create_index([("challenge_id", 1), ("user_id", 1)], unique=True)

def database():
    if db is None:
        raise HTTPException(503, "Database not configured. Add MONGO_URI in backend environment variables.")
    try:
        client.admin.command("ping")
    except Exception:
        raise HTTPException(503, "Cannot connect to MongoDB Atlas. Check MONGO_URI and Atlas network access.")
    return db

def clean(doc):
    if not doc: return doc
    doc["_id"] = str(doc["_id"])
    return doc

class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: EmailStr
    password: str = Field(min_length=8, max_length=100)
    institution: str = Field(default="", max_length=120)
    role: str = "student"

class LoginIn(BaseModel):
    email: EmailStr
    password: str

class ChallengeIn(BaseModel):
    title: str = Field(min_length=5, max_length=140)
    category: str
    location: str = Field(min_length=2, max_length=140)
    urgency: str
    description: str = Field(min_length=20, max_length=5000)
    impact: str = Field(min_length=10, max_length=2000)

class CommentIn(BaseModel):
    content: str = Field(min_length=2, max_length=2000)
    kind: str = "comment"

class StatusIn(BaseModel):
    status: str

def token_for(user):
    payload = {"sub": str(user["_id"]), "role": user.get("role","student"),
               "exp": datetime.now(timezone.utc) + timedelta(hours=TOKEN_HOURS)}
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)

def current_user(authorization: Optional[str] = Header(default=None)):
    database()
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Please log in.")
    try:
        payload = jwt.decode(authorization.split(" ",1)[1], JWT_SECRET, algorithms=[JWT_ALGORITHM])
        user = users.find_one({"_id": __import__("bson").ObjectId(payload["sub"])})
    except Exception:
        raise HTTPException(401, "Invalid or expired session. Please log in again.")
    if not user: raise HTTPException(401, "Account not found.")
    return user

def admin_user(user=Depends(current_user)):
    if user.get("role") != "admin":
        raise HTTPException(403, "Administrator access required.")
    return user

def user_public(u):
    return {"id":str(u["_id"]), "name":u["name"], "email":u["email"], "institution":u.get("institution",""), "role":u.get("role","student"), "created_at":u.get("created_at")}

def challenge_public(c, viewer_id=None):
    cid = str(c["_id"])
    return {"id":cid, "title":c["title"], "category":c["category"], "location":c["location"], "urgency":c["urgency"],
            "description":c["description"], "impact":c["impact"], "status":c.get("status","Open"),
            "author":c.get("author_name","Community member"), "author_id":c.get("author_id"),
            "votes":votes.count_documents({"challenge_id":cid}) if votes is not None else 0,
            "comments":comments.count_documents({"challenge_id":cid}) if comments is not None else 0,
            "supported": bool(viewer_id and votes.find_one({"challenge_id":cid,"user_id":viewer_id})),
            "created_at":c.get("created_at")}

@app.get("/")
def root():
    return {"name":"CivicBridge API","status":"online","docs":"/docs"}

@app.get("/api/health")
def health():
    try:
        if db is None: return {"status":"needs_configuration","database":"not configured"}
        client.admin.command("ping")
        return {"status":"healthy","database":"connected"}
    except Exception as e:
        return {"status":"degraded","database":"disconnected","detail":str(e)}

@app.post("/api/auth/register")
def register(data:RegisterIn):
    database()
    if data.role == "admin": raise HTTPException(400, "Admin accounts must be provisioned by the platform owner.")
    doc={"name":data.name.strip(),"email":data.email.lower(),"password_hash":pwd.hash(data.password),
         "institution":data.institution.strip(),"role":"student","created_at":datetime.now(timezone.utc)}
    try: result=users.insert_one(doc)
    except DuplicateKeyError: raise HTTPException(409,"An account with this email already exists.")
    doc["_id"]=result.inserted_id
    return {"token":token_for(doc),"user":user_public(doc)}

@app.post("/api/auth/login")
def login(data:LoginIn):
    database()
    user=users.find_one({"email":data.email.lower()})
    if not user or not pwd.verify(data.password,user["password_hash"]):
        raise HTTPException(401,"Incorrect email or password.")
    return {"token":token_for(user),"user":user_public(user)}

@app.get("/api/auth/me")
def me(user=Depends(current_user)): return user_public(user)

@app.get("/api/challenges")
def list_challenges(q:str="", category:str="", urgency:str="", status:str="", sort:str="recent", user=Depends(current_user)):
    database()
    query={}
    if q: query["$or"]=[{"title":{"$regex":re.escape(q),"$options":"i"}},{"description":{"$regex":re.escape(q),"$options":"i"}},{"location":{"$regex":re.escape(q),"$options":"i"}}]
    if category and category in CATEGORIES: query["category"]=category
    if urgency and urgency in URGENCIES: query["urgency"]=urgency
    if status and status in STATUSES: query["status"]=status
    order=[("created_at",1)] if sort=="oldest" else [("created_at",-1)]
    docs=challenges.find(query).sort(order).limit(150)
    return [challenge_public(c,str(user["_id"])) for c in docs]

@app.post("/api/challenges")
def create_challenge(data:ChallengeIn,user=Depends(current_user)):
    database()
    if data.category not in CATEGORIES or data.urgency not in URGENCIES: raise HTTPException(400,"Choose a valid category and urgency.")
    doc=data.model_dump()
    doc.update({"status":"Open","author_id":str(user["_id"]),"author_name":user["name"],"created_at":datetime.now(timezone.utc)})
    result=challenges.insert_one(doc)
    doc["_id"]=result.inserted_id
    return challenge_public(doc,str(user["_id"]))

@app.get("/api/challenges/{challenge_id}")
def get_challenge(challenge_id:str,user=Depends(current_user)):
    database()
    from bson import ObjectId
    try: c=challenges.find_one({"_id":ObjectId(challenge_id)})
    except Exception: c=None
    if not c: raise HTTPException(404,"Challenge not found.")
    result=challenge_public(c,str(user["_id"]))
    result["discussion"]=[{"id":str(x["_id"]),"content":x["content"],"kind":x.get("kind","comment"),"author":x["author_name"],"created_at":x["created_at"]} for x in comments.find({"challenge_id":challenge_id}).sort("created_at",1)]
    return result

@app.post("/api/challenges/{challenge_id}/vote")
def vote(challenge_id:str,user=Depends(current_user)):
    database()
    from bson import ObjectId
    try: exists=challenges.find_one({"_id":ObjectId(challenge_id)})
    except Exception: exists=None
    if not exists: raise HTTPException(404,"Challenge not found.")
    key={"challenge_id":challenge_id,"user_id":str(user["_id"])}
    old=votes.find_one(key)
    if old: votes.delete_one(key); supported=False
    else: votes.insert_one({**key,"created_at":datetime.now(timezone.utc)}); supported=True
    return {"supported":supported,"votes":votes.count_documents({"challenge_id":challenge_id})}

@app.post("/api/challenges/{challenge_id}/comments")
def add_comment(challenge_id:str,data:CommentIn,user=Depends(current_user)):
    database()
    from bson import ObjectId
    try: exists=challenges.find_one({"_id":ObjectId(challenge_id)})
    except Exception: exists=None
    if not exists: raise HTTPException(404,"Challenge not found.")
    if data.kind not in ["comment","solution"]: raise HTTPException(400,"Invalid discussion type.")
    doc={"challenge_id":challenge_id,"user_id":str(user["_id"]),"author_name":user["name"],"content":data.content.strip(),"kind":data.kind,"created_at":datetime.now(timezone.utc)}
    result=comments.insert_one(doc)
    return {"id":str(result.inserted_id),"message":"Contribution added."}

@app.get("/api/analytics")
def analytics(user=Depends(current_user)):
    database()
    total=challenges.count_documents({})
    by_category={x:challenges.count_documents({"category":x}) for x in CATEGORIES}
    by_status={x:challenges.count_documents({"status":x}) for x in STATUSES}
    return {"total_challenges":total,"total_users":users.count_documents({}),"total_votes":votes.count_documents({}),
            "total_comments":comments.count_documents({}),"by_category":by_category,"by_status":by_status}

@app.post("/api/ai/analyze")
def ai_analyze(data:ChallengeIn,user=Depends(current_user)):
    prompt=f"""Analyze this community challenge. Return concise JSON with keys summary, category, urgency, next_steps (array of exactly 3 practical, safe, community-oriented steps). Do not invent facts.
Title: {data.title}
Category selected: {data.category}
Location: {data.location}
Urgency selected: {data.urgency}
Description: {data.description}
Affected people and impact: {data.impact}"""
    if GEMINI_API_KEY:
        try:
            url=f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={GEMINI_API_KEY}"
            r=requests.post(url,json={"contents":[{"parts":[{"text":prompt}]}],"generationConfig":{"responseMimeType":"application/json"}},timeout=18)
            r.raise_for_status()
            import json
            raw=r.json()["candidates"][0]["content"]["parts"][0]["text"]
            parsed=json.loads(raw)
            return {"source":"Gemini AI","summary":parsed.get("summary",""),"category":parsed.get("category",data.category),"urgency":parsed.get("urgency",data.urgency),"next_steps":parsed.get("next_steps",[])[:3]}
        except Exception:
            pass
    text=(data.title+" "+data.description+" "+data.impact).lower()
    rules=[(("school","student","learning","education"),"Education"),(("hospital","clinic","health","patient"),"Healthcare"),
           (("pollution","waste","tree","climate","river"),"Environment"),(("bus","road","traffic","transport"),"Transport"),
           (("wheelchair","disability","accessible","ramp"),"Accessibility"),(("water","toilet","sanitation","drain"),"Water & Sanitation")]
    suggested=next((cat for words,cat in rules if any(w in text for w in words)),data.category)
    urgency=data.urgency
    summary=f"This challenge concerns {data.title.lower()} in {data.location}. It may affect the people described and would benefit from coordinated community assessment."
    steps=["Document the issue with observations and consult the people directly affected.",
           "Bring together a relevant university, community group or local organisation to validate the problem.",
           "Agree on a small, measurable pilot action, assign responsibilities and review progress."]
    return {"source":"Rule-based assistant","summary":summary,"category":suggested,"urgency":urgency,"next_steps":steps}

# Admin endpoints
@app.get("/api/admin/overview")
def admin_overview(admin=Depends(admin_user)):
    database()
    return {"users":users.count_documents({}),"challenges":challenges.count_documents({}),"votes":votes.count_documents({}),"comments":comments.count_documents({}),
            "open":challenges.count_documents({"status":"Open"}),"in_progress":challenges.count_documents({"status":"In Progress"}),"resolved":challenges.count_documents({"status":"Resolved"})}

@app.get("/api/admin/users")
def admin_users(admin=Depends(admin_user)):
    database()
    return [user_public(u) for u in users.find({},{"password_hash":0}).sort("created_at",-1).limit(500)]

@app.get("/api/admin/challenges")
def admin_challenges(admin=Depends(admin_user)):
    database()
    return [challenge_public(c) for c in challenges.find().sort("created_at",-1).limit(500)]

@app.patch("/api/admin/challenges/{challenge_id}/status")
def admin_status(challenge_id:str,data:StatusIn,admin=Depends(admin_user)):
    database()
    from bson import ObjectId
    if data.status not in STATUSES: raise HTTPException(400,"Invalid status.")
    try: result=challenges.update_one({"_id":ObjectId(challenge_id)},{"$set":{"status":data.status}})
    except Exception: result=None
    if not result or result.matched_count==0: raise HTTPException(404,"Challenge not found.")
    return {"message":"Status updated.","status":data.status}

@app.delete("/api/admin/challenges/{challenge_id}")
def admin_delete(challenge_id:str,admin=Depends(admin_user)):
    database()
    from bson import ObjectId
    try: oid=ObjectId(challenge_id)
    except Exception: raise HTTPException(400,"Invalid challenge ID.")
    if not challenges.delete_one({"_id":oid}).deleted_count: raise HTTPException(404,"Challenge not found.")
    comments.delete_many({"challenge_id":challenge_id}); votes.delete_many({"challenge_id":challenge_id})
    return {"message":"Challenge and related discussion removed."}
