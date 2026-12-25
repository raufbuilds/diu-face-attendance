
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

### 5-fold face-recognition evaluation

Run an offline person-level 5-fold evaluation against the embeddings stored in MongoDB:

```powershell
cd backend
.\.venv\Scripts\python.exe evaluation.py
```

The evaluator requires at least two students with at least five valid embeddings each. It performs held-out 5-fold genuine/impostor testing, selects a calibration threshold within each fold, and reports accuracy, precision, recall, F1, FAR, FRR, ROC-AUC, and EER.

Output is written to `backend/evaluation_output/`:

- `five_fold_metrics.json`
- `five_fold_metrics.csv`
- `five_fold_roc.png`

The current 20-embedding dataset produced mean accuracy `87.5%`, mean precision `72.76%`, mean recall `90.0%`, mean F1 `78.80%`, mean FAR `13.33%`, mean FRR `10.0%`, mean ROC-AUC `98.33%`, and pooled EER `5.0%`. The recommended cosine-distance threshold is `0.43543113737731887`. This is the threshold used by `backend/.env.example` and the local `backend/.env`.

To run a synthetic 34-student bootstrapped stress test:

```powershell
cd backend
.\.venv\Scripts\python.exe evaluation.py --synthetic-students 34 --synthetic-samples 5 --synthetic-noise 0.02 --target-accuracy 97 --target-precision 90 --output evaluation_output_synthetic_34
```

The synthetic mode creates reproducible artificial identities and must not be reported as real-world accuracy. See [FACE_RECOGNITION_SYNTHETIC_34_REPORT.md](FACE_RECOGNITION_SYNTHETIC_34_REPORT.md).

The optional notebook is [face_recognition_evaluation.ipynb](backend/notebooks/face_recognition_evaluation.ipynb).

## Model Training

The project has two separate model workflows:

### Web application: embedding-based recognition

The web application does **not retrain** Facenet512 for each student. The project uses the pretrained Facenet512 model supplied by DeepFace; its neural-network weights were trained on external face-training data before this application uses it. The weights are not retrained with DIU student images by this project.

Registered student embeddings now contribute to a locally trained recognition configuration:

1. The registered embeddings are divided person-wise into five folds.
2. Each fold creates mean embedding centroids from training samples.
3. Genuine and impostor pairs calibrate the cosine-distance threshold.
4. The final centroids from all registered embeddings and the pooled 5-fold threshold are written to `backend/trained_recognition_model.json`.
5. Attendance recognition loads that artifact and uses the trained centroids and calibrated threshold.

This is application-level model training. It does not modify Facenet512 weights. A synthetic run does not replace or overwrite the real recognition artifact.

The web enrollment/training workflow is:

1. A teacher captures five clear face samples.
2. MTCNN detects exactly one face in each sample.
3. DeepFace with the Facenet512 model extracts one embedding from each face.
4. The five embeddings are stored in the student's MongoDB record.
5. Recognition calculates the mean of the enrolled embeddings and compares the live embedding using cosine distance.
6. Offline 5-fold cross-validation tunes and evaluates the cosine-distance threshold.

```mermaid
flowchart TD
    A[Capture five student faces] --> B[MTCNN face detection]
    B --> C[Pretrained Facenet512 embedding extraction]
    C --> D[Store five embeddings in MongoDB]
    D --> E[Calculate mean student template]
    E --> F[Cosine-distance recognition]
    F --> G[Mark present or reject]

    H[Offline evaluation data] --> I[Person-level 5-fold split]
    I --> J[Train/evaluate mean templates]
    J --> K[Accuracy, precision, recall, F1, FAR, FRR, ROC-AUC, EER]
```

This "profile training" process creates an enrollment template. It does not update the neural-network weights of Facenet512.

### Legacy desktop application: LBPH model training

The retained Tkinter/OpenCV desktop application does train a separate LBPH face recognizer:

1. Webcam frames are converted to grayscale face crops.
2. Haar Cascade detects and extracts faces.
3. Images are associated with the student's numeric ID.
4. `LBPHFaceRecognizer.train()` trains the OpenCV LBPH model.
5. The trained model is saved as `TrainingImageLabel/Trainner.yml`.
6. Automatic attendance loads the saved model and predicts a student's ID.

The web and legacy applications use different recognition models and do not share trained model files or MongoDB enrollment data.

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
