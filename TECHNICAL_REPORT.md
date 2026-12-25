# DIU Smart Attendance Management System

## Technical Report

**Repository:** `raufbuilds/diu-face-attendance`

**Report scope:** Web application, face-recognition backend, MongoDB data model, legacy desktop application, security posture, testing, deployment, and improvement recommendations

**Prepared:** 26 December 2026

---

## 1. Executive Summary

The project is a face-based university attendance platform for Daffodil International University (DIU). It has a React/Next.js frontend, a Flask REST API, MongoDB persistence, MTCNN face detection, and DeepFace Facenet512 face embeddings. A legacy Tkinter/OpenCV application is retained in the repository and is not the primary web workflow.

The supported web workflow is:

1. A teacher signs in.
2. The teacher creates or manages student profiles and subjects.
3. The teacher captures five face samples for a student.
4. The teacher creates subject enrollments.
5. The teacher starts an attendance session for a subject.
6. Browser camera frames are sent to the Flask API.
7. MTCNN detects faces, Facenet512 extracts embeddings, and cosine similarity identifies enrolled students.
8. The teacher finalizes the session. Recognized students are marked present and all remaining enrolled students are marked absent.

```mermaid
flowchart LR
    A[Teacher] --> B[Next.js Frontend]
    B --> C[Flask REST API]
    C --> D[MongoDB]
    C --> E[MTCNN Detector]
    C --> F[DeepFace Facenet512]
    E --> C
    F --> C
    B --> G[Browser Webcam]
    G --> B

    H[Legacy Desktop UI] --> I[Local OpenCV LBPH]
    H --> J[Local CSV Files]
```

**Verified implementation status:**

- 23 focused backend unit tests pass.
- A teacher-scoped management API is implemented.
- MongoDB indexes and seed records are initialized at startup.
- Face profiles contain multiple embeddings for each enrolled student.
- Attendance records enforce one record per student per session.
- Legacy attendance-write routes have been retired or protected.
- Startup scripts provision local Python/Node environments and launch both servers.

---

## 2. Project Objectives

| Objective | Implementation |
|---|---|
| Automate attendance | Browser camera capture plus server-side face recognition |
| Maintain student records | MongoDB `students` collection and teacher management API |
| Organize courses | MongoDB `subjects` and `enrollments` collections |
| Support session-based attendance | `attendance_sessions` and `attendance_records` collections |
| Prevent account impersonation | Flask signed HTTP-only session cookies |
| Reduce duplicate attendance | Unique MongoDB index on `(sessionId, studentId)` |
| Support face re-enrollment | Five-sample face profile creation and explicit replacement |
| Preserve local legacy workflow | Standalone Tkinter/OpenCV desktop application |

---

## 3. Technology Stack

```mermaid
mindmap
  root((DIU Smart Attendance))
    Frontend
      Next.js 15.5.4
      React 19.1.0
      TypeScript
      Tailwind CSS
      Browser MediaDevices API
      socket.io-client
      XLSX
      Framer Motion
    Backend
      Flask
      Flask-CORS
      Flask-Bcrypt
      Flask sessions
      MTCNN
      DeepFace
      Facenet512
      OpenCV
      NumPy
      SciPy
      Pillow
    Data
      MongoDB
      PyMongo
      students
      subjects
      enrollments
      attendance_sessions
      attendance_records
      auth_users
      auth_teachers
    Legacy
      Tkinter
      OpenCV LBPH
      Haar Cascade
      pandas
      Local CSV
```

### 3.1 Frontend dependencies

- Next.js 15.5.4
- React 19.1.0
- TypeScript 5
- Tailwind CSS 4
- `@vladmandic/face-api`
- `lucide-react`
- `framer-motion`
- `socket.io-client`
- `xlsx`

### 3.2 Backend dependencies

- Flask
- Flask-CORS
- PyMongo
- Flask-Bcrypt
- DeepFace
- MTCNN
- NumPy
- OpenCV
- SciPy
- Pillow
- python-dotenv

---

## 4. System Context

```mermaid
C4Context
    title System Context
    Person(teacher, "Teacher", "Manages students, subjects, enrollments and attendance")
    Person(student, "Student", "Receives attendance results and views records")
    System(web, "DIU Smart Attendance", "Face-based attendance web platform")
    System_Ext(mongodb, "MongoDB", "Cloud or local MongoDB database")
    SystemDb(webauth, "Browser Camera", "Camera API in the teacher's browser")
    System_Ext(email, "Institution", "Existing DIU identity context")

    Rel(teacher, web, "Uses")
    Rel(student, web, "Views attendance")
    Rel(web, mongodb, "Reads/writes")
    Rel(web, webauth, "Receives JPEG frames")
    Rel(email, web, "External identity/process context")
```

The browser obtains webcam frames using `navigator.mediaDevices.getUserMedia()`. The frontend sends encoded JPEG frames to the Flask API. The server performs detection and recognition; raw webcam frames are not stored in MongoDB.

---

## 5. Logical Architecture

```mermaid
flowchart TB
    subgraph Client["Browser / Next.js"]
        UI[Pages and Dashboard]
        AUTH[Sign-in / Sign-up UI]
        CAM[CameraCapture]
        MULTI[MultiCameraCapture]
        STUDENT[Student / Attendance Views]
    end

    subgraph API["Flask API"]
        APP[app.py]
        AUTHAPI[Auth Blueprint]
        MGMT[Management Blueprint]
        FACE[Face Profile Blueprint]
        ATT[Attendance Blueprint]
        REG[Legacy Registration Blueprint]
    end

    subgraph ML["Model Layer"]
        SINGLETON[ModelManager Singleton]
        MTCNN[MTCNN]
        DF[DeepFace Facenet512]
    end

    subgraph Storage["MongoDB"]
        USERS[(auth_users)]
        TEACHERS[(auth_teachers)]
        STUDENTS[(students)]
        SUBJECTS[(subjects)]
        ENROLLMENTS[(enrollments)]
        SESSIONS[(attendance_sessions)]
        RECORDS[(attendance_records)]
    end

    UI --> AUTHAPI
    AUTH --> AUTHAPI
    CAM --> ATT
    MULTI --> FACE
    STUDENT --> MGMT

    APP --> AUTHAPI
    APP --> MGMT
    APP --> FACE
    APP --> ATT
    APP --> REG

    APP --> SINGLETON
    SINGLETON --> MTCNN
    SINGLETON --> DF
    FACE --> MTCNN
    FACE --> DF
    ATT --> MTCNN
    ATT --> DF

    AUTHAPI --> USERS
    AUTHAPI --> TEACHERS
    MGMT --> STUDENTS
    MGMT --> SUBJECTS
    MGMT --> ENROLLMENTS
    FACE --> STUDENTS
    ATT --> SESSIONS
    ATT --> RECORDS
    ATT --> ENROLLMENTS
    ATT --> STUDENTS
```

### 5.1 Model lifecycle

`ModelManager` is a thread-safe singleton created during Flask startup. It:

- Loads MTCNN once.
- Runs DeepFace Facenet512 warm-up embeddings.
- Exposes a readiness state.
- Supplies the detector to API blueprints.
- Prevents duplicate model initialization across requests.

```mermaid
stateDiagram-v2
    [*] --> Starting
    Starting --> LoadingMTCNN
    LoadingMTCNN --> WarmingDeepFace
    WarmingDeepFace --> Ready: initialization succeeds
    WarmingDeepFace --> Failed: exception
    LoadingMTCNN --> Failed
    Ready --> Healthy: health check passes
    Ready --> Degraded: database unavailable
    Healthy --> [*]
    Degraded --> [*]
    Failed --> [*]
```

## 5.2 Model Training and Profile Enrollment

The project has two materially different recognition workflows:

1. The supported web workflow uses pretrained Facenet512 embeddings and creates per-student enrollment templates.
2. The legacy desktop workflow explicitly trains an OpenCV LBPH recognizer.

### Web application

The Facenet512 network used by this project is pretrained on external face-training data and is loaded through DeepFace. The project does not train the Facenet512 neural-network weights with DIU student images. The pretrained model is used to convert each face into a numeric embedding vector.

Web enrollment means generating and storing biometric feature vectors. It now also contributes to a local application-level recognition model:

- Person-level 5-fold cross-validation trains mean-centroid templates and calibrates a cosine threshold.
- The complete registered embedding set is used to produce final per-student centroids.
- The selected threshold and centroids are persisted in `backend/trained_recognition_model.json`.
- Recognition loads this artifact instead of relying only on an environment default.
- Synthetic runs are excluded from artifact creation.

This training does not change Facenet512 network weights.

```mermaid
sequenceDiagram
    participant T as Teacher
    participant UI as Next.js Camera
    participant API as Flask
    participant M as MTCNN
    participant F as DeepFace Facenet512
    participant DB as MongoDB

    T->>UI: Capture five face samples
    UI->>API: POST five base64 images
    loop Each sample
        API->>M: Detect face
        M-->>API: One face region
        API->>F: Extract embedding
        F-->>API: Facenet512 feature vector
    end
    API->>DB: Store five embeddings and model name
    DB-->>API: Profile updated
    API-->>UI: Enrollment confirmed
```

Five vectors are stored instead of one. Recognition calculates a mean vector and compares it with a live vector using cosine distance. This is template/profile construction, not neural-network training.

### Offline 5-fold evaluation

The evaluator uses five stored vectors per eligible student. It does not retrain Facenet512.

```mermaid
flowchart LR
    A[Registered embeddings] --> B[Person-level 5-fold split]
    B --> C[Training embeddings create mean templates]
    C --> D[Held-out genuine and impostor pairs]
    D --> E[Fold threshold calibration]
    E --> F[Held-out fold testing]
    F --> G[Accuracy and precision]
    F --> H[F1 and recall]
    F --> I[FAR and FRR]
    F --> J[ROC-AUC and EER]
```

The evaluation script requires at least five valid embeddings per student and reports fold-level and pooled metrics. The 20-embedding real pilot was **87.5% accurate** with **72.76% precision**. It is insufficient to support a production accuracy claim. Synthetic and bootstrapped results are reported separately and must not be presented as real-person evidence.

### Legacy desktop application

The legacy application explicitly trains an LBPH model:

```mermaid
flowchart TD
    A[Capture grayscale face images] --> B[Associate each image with student ID]
    B --> C[LBPHFaceRecognizer.train]
    C --> D[Save Trainner.yml]
    D --> E[Automatic attendance prediction]
    E --> F[Write subject CSV]
```

Therefore, there are two meanings of "training" in this repository:

| Workflow | What is trained | Stored output |
|---|---|---|
| Web enrollment | No neural-network training; mean template generated from five embeddings | MongoDB `embeddings` |
| Legacy desktop | OpenCV LBPH recognizer | `Trainner.yml` |

---

## 6. Frontend Structure

```mermaid
flowchart TD
    ROOT[/] --> HOME[Landing Page]
    ROOT --> SIGNIN[/signin]
    ROOT --> SIGNUP[/signup]
    ROOT --> SDASH[/dashboard]

    T[/teacher] --> TDASH[/teacher/dashboard]
    TDASH --> STUDENTS[/teacher/students]
    TDASH --> SUBJECTS[/teacher/subjects]
    TDASH --> TAKE[/teacher/take-attendance]
    TDASH --> RECORDS[/student/view-attendance]

    STUDENTS --> FACE[Five-sample face enrollment]
    SUBJECTS --> ENROLL[Student-subject enrollment]
    TAKE --> SESSION[Start session]
    SESSION --> RECOGNIZE[Camera recognition]
    RECOGNIZE --> FINALIZE[Finalize session]
    FINALIZE --> RECORDS

    STUDENT[/student] --> DEMO[/student/demo-session]
    STUDENT --> UPDATE[/student/updatedetails]
    STUDENT --> VIEW[/student/view-attendance]
```

### Key frontend components

| Component/Page | Responsibility |
|---|---|
| `CameraCapture` | Starts/stops webcam, captures JPEG frames, supports manual or interval capture |
| `MultiCameraCapture` | Guides capture of five poses for face-profile registration |
| `teacher/students` | Search, create, update, import/export students and register faces |
| `teacher/subjects` | Create/update subjects and maintain enrollments |
| `teacher/take-attendance` | Start, scan, review, and finalize attendance sessions |
| `student/view-attendance` | View sessions and attendance records |
| `signin` / `signup` | Authenticate or create allowed accounts |

---

## 7. Data Model

```mermaid
erDiagram
    AUTH_TEACHER ||--o{ ATTENDANCE_SESSION : starts
    STUDENT ||--o{ ENROLLMENT : has
    SUBJECT ||--o{ ENROLLMENT : contains
    SUBJECT ||--o{ ATTENDANCE_SESSION : schedules
    ATTENDANCE_SESSION ||--o{ ATTENDANCE_RECORD : generates
    STUDENT ||--o{ ATTENDANCE_RECORD : receives

    AUTH_TEACHER {
        ObjectId _id PK
        string username
        string email
        string password_hash
        string userType
        string employeeId
        string department
    }
    STUDENT {
        string studentId PK
        ObjectId _id
        string studentName
        string section
        string academicSession
        string status
        array embeddings
        string face_embedding_model
    }
    SUBJECT {
        ObjectId _id PK
        string subjectName
        string subjectNameKey
        bool active
    }
    ENROLLMENT {
        ObjectId _id PK
        string studentId FK
        ObjectId subjectId FK
    }
    ATTENDANCE_SESSION {
        ObjectId _id PK
        ObjectId subjectId FK
        string subjectName
        string teacherId FK
        datetime startedAt
        datetime endedAt
        string status
    }
    ATTENDANCE_RECORD {
        ObjectId _id PK
        string studentId FK
        ObjectId subjectId FK
        ObjectId sessionId FK
        string attendanceDate
        string attendanceTime
        string attendanceStatus
        number recognitionConfidence
    }
```

### 7.1 Collection responsibilities

| Collection | Purpose |
|---|---|
| `auth_users` | Student authentication records |
| `auth_teachers` | Teacher authentication records |
| `students` | DIU student profiles and face embeddings |
| `subjects` | Subject catalog and active status |
| `enrollments` | Many-to-many student/subject relationship |
| `attendance_sessions` | Subject-specific class-session lifecycle |
| `attendance_records` | Final or interim Present/Absent status |

### 7.2 Database indexes

- `students.studentId`: unique partial index
- `subjects.subjectNameKey`: unique partial index
- `(enrollments.studentId, enrollments.subjectId)`: unique compound index
- `(attendance_sessions.teacherId, attendance_sessions.startedAt)`: descending session lookup
- `(attendance_sessions.subjectId, attendance_sessions.startedAt)`: subject history lookup
- `(attendance_records.sessionId, attendance_records.studentId)`: unique attendance marker
- `(attendance_records.subjectId, attendance_records.attendanceDate)`: date/report lookup

---

## 8. Authentication and Authorization

```mermaid
sequenceDiagram
    participant U as User
    participant F as Next.js
    participant A as Flask
    participant DB as MongoDB

    U->>F: Submit email/password/userType
    F->>A: POST /api/signin
    A->>DB: Find account in auth_teachers or auth_users
    DB-->>A: Account document
    A->>A: Verify bcrypt password hash
    A->>A: Create signed HTTP-only Flask session
    A-->>F: Set-Cookie + user profile JSON
    F->>F: Store non-sensitive UI identity in localStorage

    U->>F: Request teacher page
    F->>A: GET/POST with credentials include
    A->>A: Validate session user_id and user_type
    alt Not signed in
        A-->>F: 401 Authentication required
    else Signed in as student
        A-->>F: 403 Teacher access required
    else Signed in as teacher
        A->>DB: Perform authorized operation
        DB-->>A: Result
        A-->>F: JSON response
    end
```

Teacher-only operations use `teacher_required` to verify both:

- `session["user_id"]` exists.
- `session["user_type"]` is `teacher` or `admin`.

Passwords are hashed using Flask-Bcrypt. The backend does not trust `X-User-*` headers for identity. Legacy security tests verify that header-only or student-session impersonation is rejected.

---

## 9. Face Enrollment Pipeline

```mermaid
flowchart TD
    A[Teacher opens Student Management] --> B[Select student]
    B --> C[Start MultiCameraCapture]
    C --> D[Capture front]
    D --> E[Capture slight left turn]
    E --> F[Capture slight right turn]
    F --> G[Capture upward tilt]
    G --> H[Capture downward tilt]
    H --> I[POST 5 JPEG images]
    I --> J[Decode and validate 5 MB limit]
    J --> K[Convert to RGB]
    K --> L[MTCNN detection per image]
    L --> M{Exactly one face?}
    M -->|No| N[Reject capture with guidance]
    M -->|Yes| O[Check sharpness, brightness, contrast]
    O --> P{Image quality passes?}
    P -->|No| N
    P -->|Yes| Q[Facenet512 embedding]
    Q --> R[Store 5 embedding vectors]
    R --> S[Update student face profile]
```

Face-profile validation includes:

- Exactly five samples.
- Maximum 5 MB per image.
- JPEG, PNG, or WebP format.
- Minimum resolution of 320 × 240 for the management registration path.
- Exactly one detected face.
- Laplacian sharpness threshold.
- Brightness and contrast thresholds.
- Valid 512-dimensional Facenet512 features.

Face replacement is protected with `replaceExisting=false/true`; replacing an existing profile requires explicit confirmation.

---

## 10. Attendance Recognition Pipeline

```mermaid
sequenceDiagram
    participant T as Teacher
    participant C as CameraCapture
    participant F as Next.js
    participant A as Flask
    participant M as MTCNN
    participant D as DeepFace
    participant DB as MongoDB

    T->>F: Select active subject
    F->>A: GET attendance roster
    A->>DB: Read enrollments and student profiles
    DB-->>A: Roster
    A-->>F: Active subject and students

    T->>F: Start attendance
    F->>A: POST attendance session
    A->>DB: Insert active session and roster snapshot
    DB-->>A: Session ID
    A-->>F: Session details

    loop For each manual frame
        T->>C: Capture one frame
        C->>F: Base64 JPEG
        F->>A: POST recognize
        A->>M: Detect faces
        M-->>A: Face boxes
        alt Zero or multiple faces
            A-->>F: Guidance / face_not_ready
        else Exactly one usable face
            A->>D: Extract Facenet512 embedding
            D-->>A: Embedding
            A->>DB: Read enrolled candidate profiles
            DB-->>A: Embeddings
            A->>A: Mean vectors and cosine/cosine-derived distance
            alt Distance below threshold
                A->>DB: Insert Present record
                DB-->>A: Inserted or duplicate
                A-->>F: Present / duplicate
            else Unknown or low confidence
                A-->>F: Unknown / low_confidence
            end
        end
    end

    T->>F: Finalize session
    F->>A: POST finalize
    A->>DB: Insert Absent for missing roster students
    A->>DB: Mark session finalized
    DB-->>A: Summary
    A-->>F: Present/Absent records
```

### 10.1 Recognition algorithm

For each enrolled candidate:

1. Read stored embeddings.
2. Convert multiple vectors to an average vector.
3. Normalize the live and stored vectors.
4. Compute cosine similarity.
5. Derive `distance = 1 - similarity`.
6. Select the candidate with the lowest distance.
7. Accept the match when `distance < THRESHOLD`.

The default threshold is `0.6`. Confidence is reported as:

`confidence = clamp((1 - distance) × 100, 0, 100)`

```mermaid
flowchart LR
    L[Live face] --> E1[Live embedding]
    P1[Stored embedding 1] --> AVG[Candidate mean vector]
    P2[Stored embedding 2] --> AVG
    P3[Stored embedding 3] --> AVG
    P4[Stored embedding 4] --> AVG
    P5[Stored embedding 5] --> AVG
    E1 --> COS[Cosine distance]
    AVG --> COS
    COS --> TH{Distance < 0.6?}
    TH -->|Yes| MATCH[Enrolled student match]
    TH -->|No| UNKNOWN[Unknown / low confidence]
```

---

## 11. Attendance Session State

```mermaid
stateDiagram-v2
    [*] --> SubjectSelected
    SubjectSelected --> Active: POST attendance-sessions
    Active --> Active: recognition Present/Duplicate
    Active --> Active: unknown/face guidance
    Active --> Finalizing: POST finalize
    Finalizing --> Finalized: absent records inserted and session closed
    Finalized --> [*]

    Active --> Conflict: wrong teacher / stale status
    Conflict --> Active
```

Finalization snapshots the teacher-owned session roster and inserts absent records for students not already present. MongoDB’s unique session/student index prevents duplicate Present or Absent creation.

---

## 12. REST API Summary

### 12.1 Authentication

| Method | Path | Access |
|---|---|---|
| POST | `/api/signup` | Opt-in account creation |
| POST | `/api/signin` | Student/teacher |
| POST | `/api/logout` | Session |
| GET | `/api/user/profile` | Signed-in user |
| POST | `/api/switch-role` | Existing dual-role account |

### 12.2 Management

| Method | Path | Access |
|---|---|---|
| GET, POST | `/api/management/students` | Teacher |
| GET, PUT | `/api/management/students/<studentId>` | Teacher |
| GET | `/api/management/students/csv/export` | Teacher |
| POST | `/api/management/students/csv/import` | Teacher |
| POST | `/api/management/students/<studentId>/face-profile` | Teacher |
| GET, POST | `/api/management/subjects` | Teacher |
| PUT | `/api/management/subjects/<subjectId>` | Teacher |
| GET | `/api/management/students/<studentId>/enrollments` | Teacher |
| GET | `/api/management/subjects/<subjectId>/enrollments` | Teacher |
| POST | `/api/management/enrollments` | Teacher |
| DELETE | `/api/management/enrollments/<studentId>/<subjectId>` | Teacher |

### 12.3 Attendance

| Method | Path | Access |
|---|---|---|
| GET | `/api/management/subjects/<subjectId>/attendance-roster` | Teacher |
| POST | `/api/management/attendance-sessions` | Teacher |
| POST | `/api/management/attendance-sessions/<sessionId>/recognize` | Teacher |
| POST | `/api/management/attendance-sessions/<sessionId>/finalize` | Teacher |
| GET | `/api/management/attendance-sessions/<sessionId>` | Teacher |
| GET | `/api/management/subjects/<subjectId>/attendance-sessions` | Teacher |
| GET | `/health` | Public health probe |

---

## 13. Deployment and Runtime

```mermaid
flowchart LR
    subgraph Windows["Windows Host"]
        BAT[start_project.bat]
        PY[backend/.venv/python.exe]
        NODE[project-local Node 22]
        FLASK[Flask:5000]
        NEXT[Next.js:3000]
    end

    BAT -->|pip install| PY
    BAT -->|npm ci| NODE
    BAT -->|python app.py| FLASK
    BAT -->|npm run dev| NEXT

    NEXT -->|HTTP / JSON| FLASK
    FLASK -->|MongoDB protocol| CLOUD[(MongoDB)]
```

Runtime components:

- Backend: `http://localhost:5000`
- Frontend: `http://localhost:3000`
- Frontend API base: `NEXT_PUBLIC_API_BASE_URL`
- Backend CORS origins: `FRONTEND_ORIGINS`
- HTTPS-only cookie mode: `SESSION_COOKIE_SECURE=true`
- Recognition threshold: `THRESHOLD`
- MongoDB database: `DATABASE_NAME`

The `start_project.bat` script:

1. Creates or uses `backend/.venv`.
2. Installs backend requirements.
3. Copies `.env.example` if `.env` is missing.
4. Downloads a project-local Node.js runtime when absent.
5. Runs `npm ci`.
6. Clears stale `.next` cache.
7. Starts Flask and Next.js in separate terminals.
8. Opens the frontend after a readiness check.

The `stop_project.bat` script stops processes listening on ports 3000 and 5000.

---

## 14. Legacy Desktop Application

```mermaid
flowchart TD
    DESK[attendance.py Tkinter UI]
    DESK --> REG[Take Image]
    DESK --> TRAIN[Train Image]
    DESK --> AUTO[Automatic Attendance]
    DESK --> VIEW[View Attendance]

    REG --> IMG[TrainingImage]
    IMG --> TRAIN
    TRAIN --> LBPH[LBPH Face Recognizer]
    LBPH --> YAML[Trainner.yml]

    AUTO --> CAM[OpenCV Webcam]
    CAM --> HAAR[Haar Cascade]
    HAAR --> LBPH
    LBPH --> CSV[Subject CSV attendance files]
    CSV --> VIEW
```

The legacy desktop application uses:

- Tkinter for UI.
- OpenCV Haar Cascade for face detection.
- LBPH face recognition.
- Local training images.
- Local CSV and student-detail files.
- `pyttsx3` for optional spoken feedback.

This is separate from the MongoDB web system and may not share student, subject, or attendance state.

---

## 15. Testing

Backend tests run with:

```powershell
cd backend
python -m unittest discover -s tests
```

Verified result:

```text
Ran 19 tests in 1.708s
OK
```

### Test coverage areas

```mermaid
pie title Backend Test Areas
    "Seed and database behavior" : 20
    "Authorization and sessions" : 20
    "Student and subject validation" : 20
    "Attendance state and finalization" : 15
    "Face/profile validation" : 10
    "Legacy route security" : 15
```

Primary test files:

- `backend/tests/test_management.py`
- `backend/tests/test_legacy_security.py`

The test suite uses a fake MongoDB collection implementation, allowing management and authorization behavior to be tested without a live database.

---

## 16. Security and Privacy Review

### 16.1 Strengths

- Signed Flask session cookie for authentication.
- HTTP-only and configurable SameSite/Secure cookie flags.
- Server-side teacher authorization.
- Password hashing with Bcrypt.
- Explicit teacher-signup opt-in.
- Legacy header-based impersonation paths replaced or disabled.
- Base64 image size limits.
- Validated image formats and face counts.
- MongoDB unique constraints for critical relationships.
- Session ownership check prevents one teacher from modifying another teacher's session.
- Face embeddings are not returned to management UI responses.

### 16.2 Critical credential finding

The checked-in `backend/.env` is populated with database and Flask-secret values. It must not be reused or committed. In a real deployment:

1. Revoke or rotate the MongoDB credential.
2. Replace the Flask secret.
3. Add `.env` and virtual environments to `.gitignore`.
4. Purge sensitive values from Git history if they were previously committed.
5. Store production secrets in a managed secret service or environment variables.
6. Use a dedicated least-privilege database identity.

Do not publish the current `.env` values in documentation or screenshots.

### 16.3 Additional recommendations

| Priority | Recommendation |
|---|---|
| Critical | Rotate database credentials and Flask secrets |
| Critical | Restrict MongoDB network access to approved hosts |
| High | Run production Flask behind HTTPS and a reverse proxy |
| High | Add CSRF protection or SameSite/Origin verification for state-changing requests |
| High | Add rate limiting for signin, signup, recognition, and registration |
| High | Encrypt or restrict biometric embeddings at rest and document retention |
| High | Add audit logging for face profile changes and attendance finalization |
| Medium | Set secure cookie defaults for production |
| Medium | Add account-lockout or MFA for teacher accounts |
| Medium | Validate and normalize email addresses |
| Medium | Add server-side student authorization for student pages |
| Medium | Remove or clearly isolate legacy routes and source files |

---

## 17. Reliability and Operational Risks

```mermaid
flowchart TD
    R1[Model initialization failure] --> O1[Degraded / 503 health]
    R2[MongoDB unavailable] --> O2[Health degraded and API failures]
    R3[Poor lighting] --> O3[Face not ready / poor match]
    R4[Multiple faces] --> O4[Recognition rejected]
    R5[Similarity threshold too strict] --> O5[Unknown students]
    R6[Similarity threshold too loose] --> O6[False acceptance]
    R7[Lost network] --> O7[Recognition request fails]
    R8[Camera permission denied] --> O8[No frame capture]
    R9[Concurrent sessions] --> O9[Unique record constraints prevent duplicates]
```

### 17.1 Operational considerations

- The model downloads/warms during startup and can delay API availability.
- MongoDB startup checks have a 5-second selection timeout.
- The health endpoint reports models and database status but does not verify all external dependencies.
- The recognition endpoint does not store a live capture image.
- The UI uses local frames and server JSON responses.
- A live-session result is persisted immediately, even before finalization.
- Finalization derives absence from enrolled roster snapshots.
- Multiple browser tabs or repeated scans can generate duplicate results; the database unique index protects records.

---

## 18. Performance Characteristics

```mermaid
flowchart LR
    CAM[Camera frame] --> B64[Base64 encoding]
    B64 --> HTTP[HTTP upload]
    HTTP --> DECODE[Server decode]
    DECODE --> DETECT[MTCNN detection]
    DETECT --> EMB[Facenet512 extraction]
    EMB --> COMP[Cosine comparison]
    COMP --> DB[MongoDB upsert/insert]
    DB --> JSON[JSON response]
```

Expected major cost centers:

1. Base64 frame transfer.
2. MTCNN face detection.
3. DeepFace embedding extraction.
4. MongoDB candidate retrieval and in-process vector comparison.
5. MongoDB insert or duplicate check.

Candidate search is linear across enrolled students with registered profiles. Production scale should consider:

- Indexing face profiles.
- Redis or in-memory recognition cache.
- Batch embedding loading.
- Vector similarity search.
- GPU inference.
- Frame throttling and queueing.
- Horizontal API scaling only after model caching and database capacity are handled.

---

## 19. Deployment Diagram

```mermaid
flowchart TB
    subgraph LAN["User Browser"]
        CHROME[Modern Browser]
        WEBCAM[Webcam]
    end

    subgraph HOST["Windows Development Host"]
        NEXTSERVER[Next.js Server<br/>Port 3000]
        FLASKSERVER[Flask Server<br/>Port 5000]
        MODELS[MTCNN + Facenet512]
    end

    subgraph CLOUD["External Data"]
        ATLAS[(MongoDB)]
    end

    WEBCAM --> CHROME
    CHROME -->|HTML, JS, REST| NEXTSERVER
    CHROME -->|REST, signed cookie| FLASKSERVER
    FLASKSERVER --> MODELS
    FLASKSERVER -->|PyMongo| ATLAS
```

For production, the intended deployment should add:

- HTTPS/TLS.
- Reverse proxy or managed load balancer.
- Separate frontend/backend domains or controlled CORS.
- Production WSGI server.
- Secrets manager.
- MongoDB private networking.
- Monitoring and centralized logs.
- Backups and retention policy.

---

## 20. UI Screens

The repository contains project snapshots under `Project Snap/`.

| Snapshot | Intended view |
|---|---|
| [Project Snap/1.PNG](./Project%20Snap/1.PNG) | Main application view |
| [Project Snap/2.PNG](./Project%20Snap/2.PNG) | Secondary application view |
| [Project Snap/3.PNG](./Project%20Snap/3.PNG) | Workflow view |
| [Project Snap/4.PNG](./Project%20Snap/4.PNG) | Workflow view |
| [Project Snap/5.PNG](./Project%20Snap/5.PNG) | Workflow view |
| [Project Snap/6.PNG](./Project%20Snap/6.PNG) | Workflow view |
| [Project Snap/7.PNG](./Project%20Snap/7.PNG) | Attendance tabular view |
| [Project Snap/8.PNG](./Project%20Snap/8.PNG) | Additional application view |

---

## 21. Strengths

- Clear separation between web and legacy implementations.
- Modern Next.js interface.
- Teacher role enforcement for sensitive management operations.
- Idempotent MongoDB initialization and seed behavior.
- Unique constraints for subjects, enrollments, and attendance records.
- Five-sample face-profile capture improves representation over a single face image.
- Session snapshots prevent subject enrollment changes from altering an active session roster.
- Health endpoint for model/database readiness.
- Focused security and management tests.
- Startup and shutdown scripts simplify local use.

---

## 22. Limitations

1. Recognition accuracy depends on lighting, camera quality, pose, mask/glasses, and threshold calibration.
2. The project has no independent biometric accuracy benchmark or recorded test dataset.
3. The frontend contains a few hard-coded legacy API URLs despite an environment-based API constant elsewhere.
4. Local `localStorage` values are only UI state, not authentication authority.
5. The repository does not show a production WSGI deployment configuration.
6. Frontend and backend test automation is limited.
7. No formal data-retention or biometric-consent policy is shown.
8. The legacy desktop and web applications use different recognition models and data stores.
9. MongoDB document updates are not wrapped in broader transactions for every multi-step workflow.
10. No CI/CD workflow is visible in the repository.

---

## 23. Recommended Architecture Evolution

```mermaid
timeline
    title Recommended Improvement Roadmap
    Phase 1 - Security : Rotate secrets, remove .env, production cookie settings, HTTPS, rate limiting
    Phase 2 - Quality : Frontend tests, API integration tests, model benchmark, CI pipeline
    Phase 3 - Data : Audit fields, consent and retention, backup and restore procedures
    Phase 4 - Scale : Vector search, background jobs, cached model workers, API autoscaling
    Phase 5 - Governance : Role matrix, MFA, access review, monitoring and incident response
```

### 23.1 Suggested release sequence

**Release 1 — secure baseline**

- Rotate credentials.
- Remove committed secrets.
- Production HTTPS.
- CSRF/rate limiting.
- Backend and frontend environment separation.

**Release 2 — verification**

- Playwright camera/API flow tests.
- Backend integration tests with MongoDB.
- Recognition benchmark with positive/negative face pairs.
- Accuracy threshold calibration report.

**Release 3 — operations**

- Docker or managed container deployment.
- CI/CD.
- Metrics, traces, structured logs.
- Database backup and restore.
- Audit events.

**Release 4 — scale**

- Vector database or ANN index.
- Worker queue for recognition.
- GPU model service.
- Monitoring for latency and false-match rate.

---

## 24. Conclusion

This repository implements a complete DIU-focused web attendance prototype with an operational teacher/student/subject data model and face recognition pipeline. The modern web path is substantially more structured than the retained legacy desktop application: it uses a session-aware Flask API, MongoDB collections and constraints, server-side authorization, MTCNN detection, Facenet512 embeddings, and subject-session attendance finalization.

The most important remaining actions are to secure and rotate credentials, strengthen production deployment controls, benchmark recognition performance, and add CI and end-to-end tests. With those improvements, the system can progress from a capable local/institutional prototype to a maintainable production attendance platform.

