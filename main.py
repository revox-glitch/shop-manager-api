from fastapi import FastAPI

app = FastAPI()

@app.get("/")
def root():
    return {"status": "Shop Manager API running ✅"}

@app.get("/test")
def test():
    return {"message": "Test endpoint working"}