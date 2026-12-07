@echo off
cd /d D:\drift2trafo

git add -A
git commit -m "Update %date% %time%"
git push --force

echo.
echo Done.
pause