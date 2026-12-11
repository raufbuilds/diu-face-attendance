
# Face based attendance system using python and openCV

[![forthebadge made-with-python](http://ForTheBadge.com/images/badges/made-with-python.svg)](https://www.python.org/)                 
[![Python 3.9](https://img.shields.io/badge/python-3.9-blue.svg)](https://www.python.org/downloads/release/python-390/) 

## DIU web application (Flask + MongoDB + Next.js)

The web application is the supported path for DIU student and subject management. It uses MongoDB collections for students, subjects, and enrollments. On backend startup it creates unique indexes and idempotently seeds the two DIU students, two active subjects, and four initial enrollments. Seed updates do not overwrite existing student or subject edits.

### Backend

1. Install MongoDB locally or provide a MongoDB connection URI.
2. In PowerShell:

   ```powershell
   Set-Location backend
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   Copy-Item .env.example .env
   ```

3. Set `MONGODB_URI`, `DATABASE_NAME`, and a private random `FLASK_SECRET_KEY` in `backend/.env`. Set `SESSION_COOKIE_SECURE=true` when serving over HTTPS.
4. Install and start the API:

   ```powershell
   pip install -r requirements.txt
   python app.py
   ```

   The API listens on `http://localhost:5000`. Teacher signup is disabled by default; existing teacher accounts can sign in. For local-only development, teacher signup can be explicitly enabled with `ALLOW_TEACHER_SIGNUP=true`.

### Frontend

In another PowerShell window:

```powershell
Set-Location frontend
npm ci
$env:NEXT_PUBLIC_API_BASE_URL = "http://localhost:5000"
npm run dev
```

Open `http://localhost:3000`. Sign in as a teacher to access **Student Management** and **Subject Management** from the teacher dashboard. Keep the frontend and API hostnames consistent (`localhost` by default) so the browser sends the signed session cookie. For production, configure HTTPS, a protected MongoDB URI, a strong Flask secret, and the allowed frontend origins.

The current teacher identity is authenticated using a server-signed, HTTP-only session cookie for these management endpoints. Teacher self-signup is an opt-in development setting, not a production account-provisioning process.

Management API endpoints (teacher session required):

| Method | Path | Purpose |
|---|---|---|
| GET, POST | `/api/management/students` | Search/list students; create student |
| GET, PUT | `/api/management/students/<studentId>` | Read or update a student profile |
| GET, POST | `/api/management/subjects` | List or create subjects |
| PUT | `/api/management/subjects/<subjectId>` | Update a subject |
| GET | `/api/management/students/<studentId>/enrollments` | List a student's subjects |
| GET | `/api/management/subjects/<subjectId>/enrollments` | List students enrolled in a subject |
| POST | `/api/management/enrollments` | Enroll a student in a subject |
| DELETE | `/api/management/enrollments/<studentId>/<subjectId>` | Remove an enrollment |

Run the focused backend tests from the `backend` directory with `python -m unittest discover -s tests`. The API tests use an in-memory collection test double and do not require a running MongoDB server.

## Legacy desktop application

The original Tkinter/OpenCV CSV application remains available and has not been replaced by the web modules. Its existing setup and workflow are described below.

### What steps you have to follow??
- Download or clone my Repository to your device
- type `pip install -r requirements.txt` in command prompt(this will install required package for project)
- Create a `TrainingImage` folder in a project folder.
- open `attendance.py` and `automaticAttendance.py`, change all the path according to your system
- Run `attandance.py` file

### Project flow & explaination
- After you run the project you have to register your face so that system can identify you, so click on register new student
- After you click a small window will pop up in that you have to enter you ID and name and then click on `Take Image` button
- After clicking `Take Image` button A camera window will pop up and it will detect your Face and take upto 50 Images(you can change the number of Image it can take) and stored in the folder named `TrainingImage`. more you give the image to system, the better it will perform while recognising the face.
- Then you have to click on `Train Image` button, It will train the model and convert all the Image into numeric format so that computer can understand. we are training the image so that next time when we will show the same face to the computer it will easily identify the face.
- It will take some time(depends on you system).
- After training model click on `Automatic Attendance` ,you have to enter the subject name and then it can fill attendace by your face using our trained model.
- it will create `.csv` file for every subject you enter and seperate every `.csv` file according the subject
- You can view the attendance after clicking `View Attendance` button. It will show record in tabular format.

### Screenshots

### Simple UI
<img src='https://github.com/Patelrahul4884/Attendance-Management-system-using-face-recognition/blob/master/Project%20Snap/1.PNG'>

### While taking Image
![Screenshot (103)](https://user-images.githubusercontent.com/26384517/86820502-c7f44500-c0a6-11ea-9530-6317ec2059d9.png)

## While taking Attendance
![Screenshot (91)](https://user-images.githubusercontent.com/26384517/86821090-9465ea80-c0a7-11ea-9680-777923663d0c.png)

## Attendance in tabular format 
<img src='https://github.com/Patelrahul4884/Attendance-Management-system-using-face-recognition/blob/master/Project%20Snap/7.PNG'>

## Just follow me and Star⭐ my repository
