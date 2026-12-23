@echo off
setlocal

echo Stopping DIU Face Attendance servers...

powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$ports = @(3000, 5000); foreach ($port in $ports) { $connections = Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue; foreach ($connection in $connections) { if ($connection.OwningProcess) { Stop-Process -Id $connection.OwningProcess -Force -ErrorAction SilentlyContinue } } }"

echo Frontend and backend servers stopped.
pause
endlocal
