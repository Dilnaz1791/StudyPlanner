from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
import sqlite3, bcrypt, uuid

app = FastAPI(title="StudyPlanner API")
tokens = {}

def db():
    con = sqlite3.connect("study.db")
    con.row_factory = sqlite3.Row
    return con

with db() as con:
    con.execute("CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE, password TEXT)")
    con.execute("CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY, user_id INTEGER, title TEXT, subject TEXT, deadline TEXT, priority TEXT, done INTEGER DEFAULT 0)")
    con.commit()

class UserIn(BaseModel):
    username: str
    password: str

class TaskIn(BaseModel):
    title: str
    subject: str = "Общее"
    deadline: str = ""
    priority: str = "medium"
    done: bool = False

def get_user(token: str | None):
    if not token or token not in tokens:
        raise HTTPException(401, "Сначала войди")
    return tokens[token]

@app.post("/register")
def register(u: UserIn):
    h = bcrypt.hashpw(u.password.encode(), bcrypt.gensalt()).decode()
    try:
        with db() as con:
            con.execute("INSERT INTO users(username,password) VALUES(?,?)", (u.username, h))
            con.commit()
    except sqlite3.IntegrityError:
        raise HTTPException(400, "Такой юзер уже есть")
    return {"message": "Зарегистрирован"}

@app.post("/login")
def login(u: UserIn):
    with db() as con:
        row = con.execute("SELECT * FROM users WHERE username=?", (u.username,)).fetchone()
    if not row or not bcrypt.checkpw(u.password.encode(), row["password"].encode()):
        raise HTTPException(401, "Неверный логин или пароль")
    token = str(uuid.uuid4())
    tokens[token] = row["id"]
    return {"token": token}

@app.get("/tasks")
def get_tasks(authorization: str | None = Header(None)):
    uid = get_user(authorization)
    with db() as con:
        rows = con.execute("SELECT * FROM tasks WHERE user_id=? ORDER BY deadline", (uid,)).fetchall()
    return [{"id": r["id"], "title": r["title"], "subject": r["subject"], "deadline": r["deadline"], "priority": r["priority"], "done": bool(r["done"])} for r in rows]

@app.post("/tasks")
def create_task(t: TaskIn, authorization: str | None = Header(None)):
    uid = get_user(authorization)
    with db() as con:
        cur = con.execute("INSERT INTO tasks(user_id,title,subject,deadline,priority,done) VALUES(?,?,?,?,?,?)", (uid, t.title, t.subject, t.deadline, t.priority, int(t.done)))
        con.commit()
    return {"id": cur.lastrowid, "title": t.title, "subject": t.subject, "deadline": t.deadline, "priority": t.priority, "done": t.done}

@app.put("/tasks/{task_id}")
def update_task(task_id: int, t: TaskIn, authorization: str | None = Header(None)):
    uid = get_user(authorization)
    with db() as con:
        cur = con.execute("UPDATE tasks SET title=?, subject=?, deadline=?, priority=?, done=? WHERE id=? AND user_id=?", (t.title, t.subject, t.deadline, t.priority, int(t.done), task_id, uid))
        con.commit()
    if cur.rowcount == 0:
        raise HTTPException(404, "Нет такой задачи")
    return {"message": "Обновлено"}

@app.delete("/tasks/{task_id}")
def delete_task(task_id: int, authorization: str | None = Header(None)):
    uid = get_user(authorization)
    with db() as con:
        cur = con.execute("DELETE FROM tasks WHERE id=? AND user_id=?", (task_id, uid))
        con.commit()
    if cur.rowcount == 0:
        raise HTTPException(404, "Нет такой задачи")
    return {"message": "Удалено"}

@app.get("/", response_class=HTMLResponse)
def page():
    return '''
    <h1>StudyPlanner</h1>
    <input id="u" placeholder="логин" value="test">
    <input id="p" type="password" placeholder="пароль" value="1234">
    <button id="btnReg">Регистрация</button>
    <button id="btnLogin">Вход</button><hr>
    <input id="t" placeholder="Что учить?">
    <input id="s" placeholder="Предмет">
    <input id="d" type="date">
    <select id="pr"><option value="low">Низкий</option><option value="medium" selected>Средний</option><option value="high">Высокий</option></select>
    <button id="btnAdd">Добавить</button>
    <ul id="list"></ul>
    <script>
    let token = '';
    async function auth(url){
      let r = await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:document.getElementById('u').value,password:document.getElementById('p').value})});
      let d = await r.json();
      alert(d.message || d.detail || 'Готово');
      if(d.token){ token=d.token; load(); }
    }
    async function load(){
      let r = await fetch('/tasks',{headers:{Authorization:token}});
      let data = await r.json();
      let ul = document.getElementById('list');
      ul.innerHTML = '';
      for(let x of data){
        let li = document.createElement('li');
        li.textContent = x.subject + ' - ' + x.title + ' | ' + x.deadline + ' | ' + x.priority + (x.done ? ' ✅' : '');
        ul.appendChild(li);
      }
    }
    async function add(){
      let r = await fetch('/tasks',{method:'POST',headers:{'Content-Type':'application/json',Authorization:token},body:JSON.stringify({title:document.getElementById('t').value,subject:document.getElementById('s').value||'Общее',deadline:document.getElementById('d').value,priority:document.getElementById('pr').value})});
      let d = await r.json();
      if(d.detail){ alert(d.detail); return; }
      load();
    }
    document.getElementById('btnReg').onclick = function(){ auth('/register'); };
    document.getElementById('btnLogin').onclick = function(){ auth('/login'); };
    document.getElementById('btnAdd').onclick = function(){ add(); };
    </script>
    '''