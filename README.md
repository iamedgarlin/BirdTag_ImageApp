# BirdTag: An AWS-powered Serverless Media Storage System

## 1. Introduction

**BirdTag** is a cloud-based media storage system built for **Monash Birdy Buddies (MBB)** to address the challenge of managing scattered research data, including images, audio, and videos. This project delivers a centralized and secure AWS serverless platform for media storage and retrieval. Its core functionality includes:

- Automatically tagging uploaded files with bird species.
- Enabling advanced, tag-based searches.

---

## 2. Core Features

### User Authentication

- Uses **AWS Cognito** for user registration, login, and session management.
- Unauthenticated users have restricted access and are redirected to the login/registration page.
- Fine-grained permission control over AWS resources (such as S3, Lambda) is managed through **IAM Roles**.

### File Handling

- Users can upload media files to an **S3 bucket** through the UI or API.
- File uploads automatically trigger a **Lambda function**.
- **Thumbnail Generation**: Automatically creates and stores a smaller thumbnail for uploaded images.
- **Auto-Tagging**: Uses a pre-trained ML model to automatically identify bird species and generate tags.

### Data Management

- File metadata, S3 URLs, thumbnail URLs, and auto-generated tags are stored in a **DynamoDB** database for quick retrieval.
- Supports **dynamic model updates** without modifying the Lambda source code.

### Advanced Queries

- Provides a **RESTful API** via **API Gateway** to support complex queries:
  - Query by one or more tags (species) and their counts.
  - Query by filename, thumbnail URL, or file content.
  - Supports manual bulk adding or removing of tags.
  - Supports deleting files and their associated data.

### Notifications

- Uses **AWS SNS** to allow users to subscribe to specific tags.
- When a matching new file is uploaded, subscribed users receive an **email notification**.

---

## 3. Architecture

This system is entirely based on the **AWS serverless architecture** to ensure high availability, scalability, and cost-effectiveness.

### Core AWS Services

- **AWS Cognito**: User authentication and authorization.
- **Amazon S3**: Primary media file storage service.
- **AWS Lambda**: Executes core business logic (file processing, tag generation, database operations).
- **Amazon DynamoDB**: NoSQL database for storing file metadata and tags.
- **Amazon API Gateway**: Creates, publishes, and manages secure RESTful APIs.
- **AWS IAM**: Manages secure access permissions to AWS services.、

---

## 4. Setup and User Guide

### 4.1 User Authentication

- **Sign Up**: Visit the application's registration page and provide an email, name, and password to create a new account.
- **Verify**: AWS Cognito will send a verification email. Please check your inbox and complete the verification process.
- **Sign In**: Use your credentials to log into the system and access all features.

### 4.2 Uploading Files

- After logging in, navigate to the **Upload** page.
- Select one or more media files (**images, audio, videos**) and click **Upload**.
- The files will be uploaded directly to **S3**, automatically triggering the backend processing workflow (thumbnail and tag generation).

### 4.3 Querying Files

The system supports multiple ways to query stored files:

#### Query by Tags

- Enter the bird species you are interested in (e.g., `crow`) and an optional count (e.g., `{"crow": 2, "pigeon": 1}`).
- The system will return image thumbnails and video links that contain all specified tags.

#### Query by Thumbnail URL

- Enter the **thumbnail URL**.
- The system will return the URL of the corresponding full-size image.

#### Query by File Content

- Upload a **sample file**.
- The system will analyze the file to identify the birds in it and return all files in the database that contain the same birds.

### 4.4 Managing Tags and Files

#### Manual Tag Management

- Provide a list of one or more **file URLs** and the **tags** to add or remove.
- The `operation` field:
  - `1` indicates **adding** tags.
  - `0` indicates **removing** tags.

#### Deleting Files

- Provide a list of one or more **file URLs**.
- The system will permanently delete these files and their related data from **S3** and **DynamoDB**.

---