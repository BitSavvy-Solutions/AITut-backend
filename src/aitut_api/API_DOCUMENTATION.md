# AITUT API Documentation

## Overview
This Azure Functions API provides comprehensive user and course management functionality with MongoDB integration. It supports OAuth authentication (Microsoft and Google) and handles full CRUD operations for user accounts and course management.

## Base URL
```
https://aitutfunc.azurewebsites.net/api
```

## Project Structure
```
src/
├── aitut_api/
│   ├── users_api/              # Users endpoint function
│   │  ├── __init__.py
│   │  ├── function.json
│   ├── courses_api/            # Courses endpoint function
│   │  ├── __init__.py
│   │  ├── function.json
│   ├── modules_api/            # Modules endpoint function
│   │  ├── __init__.py
│   │  ├── function.json
│   ├── chapters_api/           # Chapters endpoint function
│   │  ├── __init__.py
│   │  ├── function.json
│   ├── users.py               # Users function implementation
│   ├── courses.py             # Courses function implementation
│   ├── modules.py             # Modules function implementation
│   ├── chapters.py            # Chapters function implementation
│   ├── db.py                  # Database utilities (moved here)
│   ├── host.json              # Function app configuration
│   └── requirements.txt       # Python dependencies
└── user_profile.py            # User profile utilities
```

## Authentication
Currently set to `AuthLevel.ANONYMOUS` - no authentication required for API calls.

---

## Users API

### Endpoints

#### GET /users
Retrieve all users from the database.

**Request:**
```http
GET /users
```

**Response:**
```json
{
  "success": true,
  "data": [
    {
      "userId": "uuid-string",
      "email": "string",
      "joinDate": "datetime",
      "preferredLanguage": "string",
      "role": ["student", "mentor"],
      "profile": {
        "name": "string",
        "lastActive": "datetime"
      },
      "microsoftUserId": "string",
      "googleUserId": "string",
      "authProvider": "string",
      "profilePictureUrl": "https://example.com/profile-img.jpg",
      "lastLogin": "datetime"
    }
  ],
  "count": 1
}
```

#### GET /users/{id}
Retrieve a specific user by their userId (UUID).

**Request:**
```http
GET /users/{userId}
```

**Response:**
```json
{
  "success": true,
  "data": {
    "userId": "uuid-string",
    "email": "string",
    "joinDate": "datetime",
    "preferredLanguage": "string",
    "role": ["student", "mentor"],
    "profile": {
      "name": "string",
      "lastActive": "datetime"
    },
    "microsoftUserId": "string",
    "googleUserId": "string",
    "authProvider": "string",
    "profilePictureUrl": "https://example.com/profile-img.jpg",
    "lastLogin": "datetime"
  }
}
```

#### POST /users
Create a new user account.

**Request:**
```http
POST /users
Content-Type: application/json

{
  "email": "string",
  "preferredLanguage": "string",
  "name": "string",
  "microsoftUserId": "string",
  "googleUserId": "string",
  "authProvider": "string",
  "profilePictureUrl": "https://example.com/profile-img.jpg",
  "lastLogin": "datetime"
}
```

**Required Fields:**
- `email` (string): Valid email address
- `preferredLanguage` (string): User's preferred language
- `name` (string): User's display name (minimum 2 characters, only letters, spaces, hyphens, apostrophes, and periods allowed)

**Optional Fields:**
- `microsoftUserId` (string): Microsoft OAuth user ID
- `googleUserId` (string): Google OAuth user ID
- `authProvider` (string): Authentication provider ("microsoft", "google", or "both")
- `profilePictureUrl` (string): URL to user's profile picture
- `lastLogin` (string): ISO timestamp of last login

**Response:**
```json
{
  "success": true,
  "message": "User created successfully",
  "userId": "uuid-string",
  "email": "string",
  "name": "string",
  "preferredLanguage": "string",
  "role": ["student", "mentor"],
  "joinDate": "datetime"
}
```

#### PUT /users/{id}
Update an existing user's information.

**Request:**
```http
PUT /users/{userId}
Content-Type: application/json

{
  "name": "updated_string",
  "preferredLanguage": "updated_string",
  "profilePictureUrl": "https://example.com/new-profile.jpg"
}
```

**Updatable Fields:**
- `email` (string): Valid email address
- `preferredLanguage` (string): User's preferred language
- `name` (string): User's display name (minimum 2 characters, validated format)
- `microsoftUserId` (string): Microsoft OAuth user ID
- `googleUserId` (string): Google OAuth user ID
- `authProvider` (string): Authentication provider
- `profilePictureUrl` (string): Profile picture URL
- `lastLogin` (string): Last login timestamp

**Note:** `profile.lastActive` is automatically updated on every PUT request.

**Response:**
```json
{
  "success": true,
  "message": "User updated successfully",
  "data": {
    "userId": "uuid-string",
    "email": "string",
    "joinDate": "datetime",
    "preferredLanguage": "string",
    "role": ["student", "mentor"],
    "profile": {
      "name": "string",
      "lastActive": "datetime"
    },
    "profilePictureUrl": "https://example.com/new-profile.jpg"
  }
}
```

#### DELETE /users/{id}
Delete a user account.

**Request:**
```http
DELETE /users/{userId}
```

**Response:**
```json
{
  "success": true,
  "message": "User {userId} deleted successfully"
}
```

---

## Courses API

### Endpoints

#### GET /courses
Retrieve all courses from the database.

**Request:**
```http
GET /courses
```

**Response:**
```json
{
  "success": true,
  "data": [
    {
      "title": "Introduction to Python",
      "description": "Learn Python programming from scratch",
      "slug": "intro-to-python",
      "created_at": "2025-01-15T10:30:00Z",
      "updated_at": "2025-01-15T10:30:00Z"
    }
  ],
  "count": 1
}
```

#### GET /courses/{id}
Retrieve a specific course by MongoDB ObjectId with joined modules and chapters.

**Request:**
```http
GET /courses/{courseId}
```

**Response:**
```json
{
  "success": true,
  "data": {
    "_id": "507f1f77bcf86cd799439011",
    "title": "Introduction to Python",
    "description": "Learn Python programming from scratch",
    "slug": "intro-to-python",
    "created_at": "2025-01-15T10:30:00Z",
    "updated_at": "2025-01-15T10:30:00Z",
    "modules": [
      {
        "moduleId": "module-001",
        "title": "Getting Started",
        "courseId": "507f1f77bcf86cd799439011"
      }
    ],
    "all_chapters": [
      {
        "moduleId": "module-001",
        "title": "Introduction to Variables"
      }
    ]
  }
}
```

#### POST /courses
Create a new course.

**Request:**
```http
POST /courses
Content-Type: application/json

{
  "title": "Introduction to Python",
  "description": "Learn Python programming from scratch",
  "slug": "intro-to-python"
}
```

**Required Fields:**
- `title` (string): Course title
- `description` (string): Course description
- `slug` (string): URL-friendly identifier

**Response:**
```json
{
  "success": true,
  "message": "Course created"
}
```

#### PUT /courses/{id}
Update an existing course.

**Request:**
```http
PUT /courses/{courseId}
Content-Type: application/json

{
  "title": "Updated Course Title",
  "description": "Updated description"
}
```

**Response:**
```json
{
  "success": true,
  "message": "Course updated"
}
```

#### DELETE /courses/{id}
Delete a course and cascade delete all related modules and chapters.

**Request:**
```http
DELETE /courses/{courseId}
```

**Response:**
```json
{
  "success": true,
  "message": "Course and related data deleted"
}
```

---

## Modules API

### Endpoints

#### GET /modules
Retrieve all modules from the database.

**Request:**
```http
GET /modules
```

**Response:**
```json
{
  "success": true,
  "data": [
    {
      "courseId": "507f1f77bcf86cd799439011",
      "title": "Getting Started",
      "moduleId": "module-001",
      "created_at": "2025-01-15T10:30:00Z",
      "updated_at": "2025-01-15T10:30:00Z"
    }
  ]
}
```

#### GET /modules?courseId={courseId}
Retrieve modules for a specific course.

**Request:**
```http
GET /modules?courseId=507f1f77bcf86cd799439011
```

**Response:**
```json
{
  "success": true,
  "data": [
    {
      "courseId": "507f1f77bcf86cd799439011",
      "title": "Getting Started",
      "moduleId": "module-001",
      "created_at": "2025-01-15T10:30:00Z",
      "updated_at": "2025-01-15T10:30:00Z"
    }
  ]
}
```

#### POST /modules
Create a new module.

**Request:**
```http
POST /modules
Content-Type: application/json

{
  "courseId": "507f1f77bcf86cd799439011",
  "title": "Getting Started",
  "moduleId": "module-001"
}
```

**Required Fields:**
- `courseId` (string): MongoDB ObjectId of the parent course
- `title` (string): Module title
- `moduleId` (string): Unique module identifier

**Response:**
```json
{
  "success": true,
  "message": "Module created"
}
```

---

## Chapters API

### Endpoints

#### GET /chapters
Retrieve all chapters from the database.

**Request:**
```http
GET /chapters
```

**Response:**
```json
{
  "success": true,
  "data": [
    {
      "moduleId": "module-001",
      "title": "Introduction to Variables",
      "created_at": "2025-01-15T10:30:00Z",
      "updated_at": "2025-01-15T10:30:00Z"
    }
  ]
}
```

#### GET /chapters?moduleId={moduleId}
Retrieve chapters for a specific module.

**Request:**
```http
GET /chapters?moduleId=module-001
```

**Response:**
```json
{
  "success": true,
  "data": [
    {
      "moduleId": "module-001",
      "title": "Introduction to Variables",
      "created_at": "2025-01-15T10:30:00Z",
      "updated_at": "2025-01-15T10:30:00Z"
    }
  ]
}
```

#### POST /chapters
Create a new chapter.

**Request:**
```http
POST /chapters
Content-Type: application/json

{
  "moduleId": "module-001",
  "title": "Introduction to Variables"
}
```

**Required Fields:**
- `moduleId` (string): Unique module identifier
- `title` (string): Chapter title

**Response:**
```json
{
  "success": true,
  "message": "Chapter created"
}
```

---

## Error Responses

### 400 Bad Request
```json
{
  "success": false,
  "error": "Missing required fields",
  "message": "Missing required fields: email, preferredLanguage, name"
}
```
```json
{
  "success": false,
  "error": "Invalid name",
  "message": "Name must be at least 2 characters long"
}
```
```json
{
  "success": false,
  "error": "Invalid JSON",
  "message": "Request body must be valid JSON"
}
```

### 404 Not Found
```json
{
  "success": false,
  "error": "User not found",
  "message": "User with ID {userId} not found"
}
```
```json
{
  "success": false,
  "error": "Course not found"
}
```

### 405 Method Not Allowed
```json
{
  "success": false,
  "error": "Method not allowed",
  "message": "HTTP method PATCH is not supported"
}
```

### 409 Conflict
#### POST Error response
```json
{
  "success": false,
  "error": "User already exists",
  "message": "A user with this email already exists"
}
```
#### PUT Error response
```json
{
  "success": false,
  "error": "Email already exists",
  "message": "A user with this email already exists"
}
```

### 500 Internal Server Error
```json
{
  "success": false,
  "error": "Database operation failed",
  "message": "An unexpected error occurred. Please try again later."
}
```
```json
{
  "success": false,
  "error": "Database connection failed",
  "message": "Unable to connect to course collection (via get_collection)"
}
```

---

## Data Models

### User Schema
```json
{
  "userId": "string (UUID)",
  "email": "string (email address)",
  "joinDate": "string (ISO timestamp)",
  "preferredLanguage": "string",
  "role": ["student", "mentor"],
  "profile": {
    "name": "string",
    "lastActive": "string (ISO timestamp)"
  },
  "microsoftUserId": "string (optional)",
  "googleUserId": "string (optional)",
  "authProvider": "string (optional)",
  "profilePictureUrl": "string (optional)",
  "lastLogin": "string (ISO timestamp, optional)"
}
```

### Course Schema
```json
{
  "_id": "string (MongoDB ObjectId)",
  "title": "string",
  "description": "string",
  "slug": "string",
  "created_at": "string (ISO timestamp)",
  "updated_at": "string (ISO timestamp)"
}
```

### Module Schema
```json
{
  "courseId": "string (MongoDB ObjectId)",
  "title": "string",
  "moduleId": "string",
  "created_at": "string (ISO timestamp)",
  "updated_at": "string (ISO timestamp)"
}
```

### Chapter Schema
```json
{
  "moduleId": "string",
  "title": "string",
  "created_at": "string (ISO timestamp)",
  "updated_at": "string (ISO timestamp)"
}
```

### Extended Course Schema (Future Implementation)
```json
{
  "courseId": "string (UUID)",
  "title": "string",
  "description": "string",
  "slug": "string",
  "instructor_name": "string",
  "difficulty_level": "string",
  "duration_hours": 1.5,
  "category": "string",
  "tags": ["string"],
  "thumbnail_url": "string (URL)",
  "is_published": true,
  "created_at": "string (ISO timestamp)",
  "updated_at": "string (ISO timestamp)",
  "module_ids": ["string (ObjectId)"]
}
```

### Extended Module Schema (Future Implementation)
```json
{
  "moduleId": "string (UUID)",
  "title": "string",
  "order": 1,
  "summary_url": "string (URL)",
  "course_id": "string (ObjectId)",
  "learning_objectives": "string",
  "time_duration": 60,
  "is_preview": true,
  "module_type": "string",
  "created_at": "string (ISO timestamp)",
  "updated_at": "string (ISO timestamp)"
}
```

### Extended Chapter Schema (Future Implementation)
```json
{
  "chapterId": "string (UUID)",
  "title": "string",
  "order": 1,
  "module_id": "string (ObjectId)",
  "homework": "string",
  "description": "string",
  "is_completed": false,
  "duration_minutes": 30,
  "video_quality": "string",
  "created_at": "string (ISO timestamp)",
  "updated_at": "string (ISO timestamp)"
}
```

### Material Schema (Future Implementation)
```json
{
  "materialId": "string (UUID)",
  "type": "string",
  "title": "string",
  "url": "string (URL)",
  "content": "string",
  "chapter_id": "string (ObjectId)",
  "file_size_mb": 12.5,
  "format": "string",
  "access_level": "string",
  "upload_date": "string (ISO timestamp)"
}
```

---

## Environment Variables Required

- `MONGODB_URI`: MongoDB connection string
- `USERS_DB_NAME`: Name of the MongoDB database (users)
- `USERS_COLLECTION_NAME`: Name of the collection storing user data
- `COURSE_DB_NAME`: Name of the MongoDB database (courses)
- `COURSE_COLLECTION_NAME`: Name of the collection storing course data
- `MODULES_COLLECTION_NAME`: Name of the collection storing module data
- `CHAPTERS_COLLECTION_NAME`: Name of the collection storing chapter data

---

## Function Configuration

### Users Function
- **Function Folder**: `users_api/`
- **Implementation File**: `users.py`
- **Route**: `/users/{id?}`
- **Supported Methods**: GET, POST, PUT, DELETE
- **Auth Level**: Anonymous

### Courses Function
- **Function Folder**: `courses_api/`
- **Implementation File**: `courses.py`
- **Route**: `/courses/{id?}`
- **Supported Methods**: GET, POST, PUT, DELETE
- **Auth Level**: Anonymous

### Modules Function
- **Function Folder**: `modules_api/`
- **Implementation File**: `modules.py`
- **Route**: `/modules`
- **Supported Methods**: GET, POST
- **Auth Level**: Anonymous

### Chapters Function
- **Function Folder**: `chapters_api/`
- **Implementation File**: `chapters.py`
- **Route**: `/chapters`
- **Supported Methods**: GET, POST
- **Auth Level**: Anonymous

---

## Features

### Users API
- **OAuth Integration**: Supports Microsoft and Google OAuth user IDs
- **Email Validation**: Basic email format validation with uniqueness check
- **Name Validation**: Enforces minimum length and valid character patterns
- **UUID Generation**: Automatically generates UUID for new users instead of using email
- **Automatic Timestamps**: Tracks join date and last active time
- **Flexible Updates**: Only updates provided fields in PUT requests
- **Comprehensive Error Handling**: Detailed error messages for debugging
- **Duplicate Prevention**: Prevents creation of users with existing email addresses
- **Enhanced Validation**: Stricter validation for name fields and email uniqueness

### Courses API
- **Complete CRUD Operations**: Create, Read, Update, Delete courses
- **Hierarchical Data**: Supports course → module → chapter relationships
- **Aggregation Pipeline**: GET single course includes joined modules and chapters
- **Cascade Delete**: Deleting a course removes all associated modules and chapters
- **Automatic Timestamps**: Tracks creation and update times
- **MongoDB Integration**: Uses ObjectId for course identification
- **Comprehensive Error Handling**: Detailed error responses for all operations

### Modules API
- **Course Association**: Links modules to parent courses via courseId
- **Filtering**: Supports filtering modules by courseId
- **Unique Identification**: Uses custom moduleId for referencing
- **Automatic Timestamps**: Tracks creation and update times

### Chapters API
- **Module Association**: Links chapters to parent modules via moduleId
- **Filtering**: Supports filtering chapters by moduleId
- **Automatic Timestamps**: Tracks creation and update times

---

## Usage Examples

### Users API

#### Create a new user
```bash
curl -X POST https://aitutfunc.azurewebsites.net/api/users \
  -H "Content-Type: application/json" \
  -d '{
    "email": "john.doe@example.com",
    "preferredLanguage": "en",
    "name": "John Doe",
    "authProvider": "microsoft"
  }'
```

#### Get all users
```bash
curl https://aitutfunc.azurewebsites.net/api/users
```

#### Get specific user
```bash
curl https://aitutfunc.azurewebsites.net/api/users/{userId}
```

#### Update user
```bash
curl -X PUT https://aitutfunc.azurewebsites.net/api/users/{userId} \
  -H "Content-Type: application/json" \
  -d '{
    "name": "John Updated",
    "preferredLanguage": "es"
  }'
```

#### Delete user
```bash
curl -X DELETE https://aitutfunc.azurewebsites.net/api/users/{userId}
```

### Courses API

#### Create a new course
```bash
curl -X POST https://aitutfunc.azurewebsites.net/api/courses \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Introduction to Python",
    "description": "Learn Python programming from scratch",
    "slug": "intro-to-python"
  }'
```

#### Get all courses
```bash
curl https://aitutfunc.azurewebsites.net/api/courses
```

#### Get specific course with modules and chapters
```bash
curl https://aitutfunc.azurewebsites.net/api/courses/{courseId}
```

#### Update course
```bash
curl -X PUT https://aitutfunc.azurewebsites.net/api/courses/{courseId} \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Updated Course Title",
    "description": "Updated description"
  }'
```

#### Delete course
```bash
curl -X DELETE https://aitutfunc.azurewebsites.net/api/courses/{courseId}
```

### Modules API

#### Create a new module
```bash
curl -X POST https://aitutfunc.azurewebsites.net/api/modules \
  -H "Content-Type: application/json" \
  -d '{
    "courseId": "507f1f77bcf86cd799439011",
    "title": "Getting Started",
    "moduleId": "module-001"
  }'
```

#### Get modules for a course
```bash
curl https://aitutfunc.azurewebsites.net/api/modules?courseId=507f1f77bcf86cd799439011
```

### Chapters API

#### Create a new chapter
```bash
curl -X POST https://aitutfunc.azurewebsites.net/api/chapters \
  -H "Content-Type: application/json" \
  -d '{
    "moduleId": "module-001",
    "title": "Introduction to Variables"
  }'
```

#### Get chapters for a module
```bash
curl https://aitutfunc.azurewebsites.net/api/chapters?moduleId=module-001
```

---

## Development Notes

### Current Implementation Status
- **Users API**: ✅ Complete with full CRUD operations
- **Courses API**: ✅ Complete with full CRUD operations and aggregation
- **Modules API**: ✅ Complete with GET and POST operations
- **Chapters API**: ✅ Complete with GET and POST operations

### Key Implementation Details
1. **UUID Implementation**: userId uses UUID instead of email as unique identifier
2. **MongoDB Integration**: Courses use ObjectId for database operations
3. **Hierarchical Relationships**: Course → Module → Chapter structure implemented
4. **Cascade Operations**: Deleting courses removes all related modules and chapters
5. **Aggregation Pipeline**: Single course retrieval includes joined modules and chapters
6. **Enhanced Validation**: Comprehensive validation for all required fields
7. **Error Handling**: Detailed error responses for debugging and user feedback

### API Status
- **Testing Status**: ⚠️ APIs are currently in development/testing phase
- **Authentication**: Currently allows anonymous access (no authentication required)
- **Database**: MongoDB integration fully implemented
- **Timestamps**: All entities automatically track creation and update times

### Next Steps
1. Implement PUT/DELETE operations for modules and chapters
2. Add course enrollment system
3. Implement instructor-course relationships
4. Add course search and filtering capabilities
5. Implement course progress tracking
6. Add authentication and authorization
7. Implement materials API for chapter content

---

## API Versioning
Current API version: v1 (implicit)
Future versions will be explicitly versioned in the URL path.