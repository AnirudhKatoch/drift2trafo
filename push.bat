@echo off
cd /d E:\drift2trafo
set /p msg=Commit message: 
if "%msg%"=="" set msg=Update
git add .
git commit -m "%msg%"
git push
pause