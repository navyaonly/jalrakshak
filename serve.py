"""Single-process hosting entrypoint. The scheduler is part of the application lifespan."""
import os
import uvicorn
if __name__=='__main__':
    os.environ.setdefault('JALRAKSHAK_ARCHIVES','1')
    uvicorn.run('day15:app',host=os.getenv('HOST','0.0.0.0'),port=int(os.getenv('PORT','8000')),
                workers=1,server_header=False,timeout_keep_alive=8,timeout_graceful_shutdown=40,
                limit_concurrency=int(os.getenv('MAX_CONNECTIONS','100')),access_log=False)
