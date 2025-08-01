#!/bin/bash

echo "server start"



python3 -m uvicorn openbiomed.scripts.run_server:app \
    --host 0.0.0.0 \
    --port 8082 \
    --log-level info > \\wsl.localhost\Ubuntu-22.04\home\auftakt\huashi\OpenBioMed-main\tmp\server.log 2>&1 &

python3 -m uvicorn openbiomed.scripts.run_server_workflow:app \
    --host 0.0.0.0 \
    --port 8083 \
    --log-level info > \\wsl.localhost\Ubuntu-22.04\home\auftakt\huashi\OpenBioMed-main\tmp\workflow.log 2>&1 &

tail -f /dev/null