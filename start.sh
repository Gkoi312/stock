
cd workspace/douyin-downloader
pm2 start douyinServer.py

cd workspace/quanlai
pm2 start app.py
pm2 start quant_server.py


cd workspace/quanlai/frontend/
pm2 serve dist 5173 --name "frontend" --spa