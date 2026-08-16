# Patient Care Management System for Healthcare Services

### Infosys Springboard 7.0 Internship – Group 2 | Batch 1

**AI-Powered Healthcare • Smart Monitoring • Digital Patient Care**

---

## Project Information

**Project Title:** Patient Care Management System for Healthcare Services

**Application Name:** IPCMS+ (Integrated Patient Care Management System)

**Developed By:** Reshma Umamaheswaran

**Email:** reshmaumamaheswaran@gmail.com

**Mentor:** Ajay Kumar B

**Program:** Infosys Springboard 7.0 Internship

**Training:** 40-Day Virtual Internship, 2026

**Technology Domain:** AI-Powered Healthcare Management System

---

## About the Project

The **Patient Care Management System for Healthcare Services** is an AI-powered healthcare management application designed to connect patients, doctors, administrators, and pharmacy services through a single integrated platform.

The system provides role-based access and allows each user to access only the information and operations relevant to their role.

The application combines healthcare management with modern technologies such as **Artificial Intelligence, Retrieval-Augmented Generation (RAG), Optical Character Recognition (OCR), Speech-to-Text, Text-to-Speech, multilingual interaction, MySQL database management, role-based authentication, pharmacy inventory management, e-prescriptions, appointment scheduling, analytics, and automated email communication**.

The main objective of the project is to provide a centralized digital platform that simplifies healthcare administration, improves communication between patients and doctors, and provides intelligent assistance while maintaining appropriate data access restrictions.

---

# Key Objectives

- Provide a centralized healthcare management platform.
- Implement secure role-based authentication.
- Provide separate portals for Administrators, Doctors, and Patients.
- Manage patient and doctor information efficiently.
- Enable appointment booking and management.
- Provide digital prescriptions and prescription reports.
- Manage pharmacy medicines and inventory.
- Provide AI-powered healthcare assistance.
- Support document and medical-image analysis using OCR.
- Provide multilingual voice interaction.
- Automatically send doctor credentials through SMTP.
- Maintain patient data privacy through role-based access control.
- Provide healthcare analytics and monitoring features.
- Integrate AI with existing healthcare knowledge using RAG.

---

# User Roles

The system provides three primary roles.

### 1. Administrator

The Administrator manages the overall healthcare system.

Main responsibilities include:

- Administrator login and authentication
- Patient record management
- Doctor account creation
- Doctor account management
- Automatic doctor credential delivery through SMTP
- Pharmacy management
- Medicine inventory management
- Medicine image uploading
- Stock addition and removal
- Low-stock monitoring
- Prescription monitoring
- Appointment monitoring
- Healthcare analytics
- Role-based system administration

---

### 2. Doctor

Doctors can manage their assigned patients and healthcare activities.

Main features include:

- Doctor login
- Patient record access
- Patient health information
- Appointment management
- Patient availability management
- Prescription creation
- Prescription management
- Pharmacy and medicine information
- AI-powered Doctor Assistant
- Medical document/image analysis
- OCR-based text extraction
- Voice interaction
- Multilingual AI interaction
- Health reports
- Analytics and patient monitoring

---

### 3. Patient

Patients can access their own healthcare information through the Patient Portal.

Main features include:

- Patient registration and login
- Personal dashboard
- Health records
- Vital monitoring
- Health analytics
- Appointment booking
- Doctor availability
- My Appointments
- Same-day/on-the-spot appointment support
- Prescription viewing
- Prescription PDF/report viewing
- Medicine information
- Pharmacy browsing
- Medical document/image uploading
- OCR-based document analysis
- AI healthcare chatbot
- Voice interaction
- Multilingual interaction
- Text-to-Speech responses

---

# System Architecture

The application follows a modular architecture where the user interface, authentication, database, business services, AI components, and supporting utilities are separated into dedicated modules.

The major components are:

```text
User Interface
      │
      ├── Administrator Portal
      ├── Doctor Portal
      └── Patient Portal
              │
              ▼
      Authentication Layer
              │
              ▼
      Service / Business Logic Layer
              │
      ┌───────┼────────┐
      ▼       ▼        ▼
   MySQL     AI       OCR
  Database   RAG    Document
             │       Analysis
             ▼
        External AI Services