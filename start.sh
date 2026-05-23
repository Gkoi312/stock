
cd ～/workspace/douyin-downloader
pm2 start douyinServer.py

cd ～/workspace/quanlai
pm2 start app.py
pm2 start quant_server.py
pm2 start blog_server.py
pm2 start --name "akshare-mcp" /bin/bash -- -c "uvx akshare-one-mcp --streamable-http --host 127.0.0.1 --port 8082"

cd ～/workspace/quanlai/frontend/
pm2 serve dist 5173 --name "frontend" --spa