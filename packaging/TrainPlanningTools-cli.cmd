@echo off
REM Train Planning Tools from a Command Prompt: runs TrainPlanningTools.exe (beside this file) with the
REM options given, shows what it prints and waits for it, then returns its exit code (0 done, 1 failed,
REM 2 given wrongly). Example: TrainPlanningTools-cli statspack --xml PLAN.xml --trent VL29.docx
"%~dp0TrainPlanningTools.exe" %*
exit /b %ERRORLEVEL%
