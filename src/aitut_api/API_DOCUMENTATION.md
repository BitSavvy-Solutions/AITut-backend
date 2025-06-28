# AITUT API Documentation

## Overview
This Azure Functions API provides comprehensive user and course management functionality with MongoDB integration. It supports OAuth authentication (Microsoft and Google) and handles full CRUD operations for user accounts and course management.

## Base URL
```
https://your-function-app.azurewebsites.net/api
```

## Project Structure
```
src/
│ └── aitut_api/
│   ├── users_api/              # Users endpoint function
│   │  ├── __init__.py
│   │  ├── function.json
│   ├── courses_api/            # Courses endpoint function (upcoming)
│   │  ├── __init__.py
│   │  ├── function.json
│   ├── users.py               # Users function implementation
│   ├── courses.py             # Courses function implementation (upcoming)
│   ├── host.json              # Function app configuration
│   └── requirements.txt       # Python dependencies
├── db.py                      # Database utilities
├── user_profile.py            # User profile utilities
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
      "userId": "string",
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
Retrieve a specific user by their userId (email).

**Request:**
```http
GET /users/{userId}
```

**Response:**
```json
{
  "success": true,
  "data": {
    "userId": "string",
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
- `name` (string): User's display name

**Optional Fields:**
- `microsoftUserId` (string): Microsoft OAuth user ID
- `googleUserId` (string): Google OAuth user ID
- `authProvider` (string): Authentication provider ("microsoft", "google", or "both")
- `profilePictureUrl` (string): URL to user's profile picture
- `lastLogin` (string): ISO timestamp of last login

**Response:**
```json
{
  "message": "User created successfully",
  "userId": "string",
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
- `name` (string): User's display name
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
    "userId": "string",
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
  "message": "User user@example.com deleted successfully"
}
```

---

## Courses API (Upcoming)

### Planned Endpoints

#### GET /courses
Retrieve all courses from the database.

#### GET /courses/{id}
Retrieve a specific course by courseId.

#### POST /courses
Create a new course.

#### PUT /courses/{id}
Update an existing course.

#### DELETE /courses/{id}
Delete a course.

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

### 404 Not Found
```json
{
  "success": false,
  "error": "User not found",
  "message": "User with ID user@example.com not found"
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
```json
{
  "success": false,
  "error": "User already exists",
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

---

## Data Models

### User Schema
```json
{
  "userId": "string (email address)",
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

---

## Environment Variables Required

- `MONGODB_URI`: MongoDB connection string
- `DATABASE_NAME`: Name of the MongoDB database
- `COLLECTION_NAME`: Name of the collection storing user data
- `COURSES_COLLECTION_NAME`: Name of the collection storing course data (upcoming)

---

## Function Configuration

### Users Function
- **Function Folder**: `users_api/`
- **Implementation File**: `users.py`
- **Route**: `/users/{id?}`
- **Supported Methods**: GET, POST, PUT, DELETE
- **Auth Level**: Anonymous

### Courses Function (Upcoming)
- **Function Folder**: `courses_api/`
- **Implementation File**: `courses.py`
- **Route**: `/courses/{id?}`
- **Supported Methods**: GET, POST, PUT, DELETE
- **Auth Level**: Anonymous

---

## Features

### Users API
- **OAuth Integration**: Supports Microsoft and Google OAuth user IDs
- **Email Validation**: Basic email format validation
- **Automatic Timestamps**: Tracks join date and last active time
- **Flexible Updates**: Only updates provided fields in PUT requests
- **Comprehensive Error Handling**: Detailed error messages for debugging
- **Duplicate Prevention**: Prevents creation of users with existing email addresses

### Courses API (Upcoming)
---

## Usage Examples

### Users API

#### Create a new user
```bash
curl -X POST https://your-function-app.azurewebsites.net/api/users \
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
curl https://your-function-app.azurewebsites.net/api/users
```

#### Get specific user
```bash
curl https://your-function-app.azurewebsites.net/api/users/john.doe@example.com
```

#### Update user
```bash
curl -X PUT https://your-function-app.azurewebsites.net/api/users/john.doe@example.com \
  -H "Content-Type: application/json" \
  -d '{
    "name": "John Updated",
    "preferredLanguage": "es"
  }'
```

#### Delete user
```bash
curl -X DELETE https://your-function-app.azurewebsites.net/api/users/john.doe@example.com
```

---

## Development Notes

### Current Implementation
- The `userId` field uses the email address as the unique identifier
- All datetime fields are stored and returned in ISO format
- The `_id` field from MongoDB is automatically removed from responses
- Users are assigned both "student" and "mentor" roles by default
- The API currently allows anonymous access (no authentication required)
- Optional OAuth fields are only included in the document if provided

### Next Steps for Courses API
1. Create `courses_api/` folder with `__init__.py` and `function.json`
2. Implement `courses.py` with CRUD operations
3. Design course enrollment system
4. Implement instructor-course relationships
5. Add course search and filtering capabilities
6. Implement course progress tracking

### Database Collections
- **users**: Stores user account information
- **courses**: Will store course information and content

---

## API Versioning
Current API version: v1 (implicit)
Future versions will be explicitly versioned in the URL path.