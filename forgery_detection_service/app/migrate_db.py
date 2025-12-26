from app.database import Base,engine;import time
if __name__=="__main__":
    for _ in range(5):
        try:Base.metadata.create_all(bind=engine);print("DB Ready");break
        except:time.sleep(2)
