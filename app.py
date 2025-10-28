# app.py - COMPLETE CODE WITH ALL HTML TEMPLATES
from flask import Flask, request, jsonify, render_template_string, session, redirect, url_for
from functools import wraps
import PyPDF2
import re
import html
import json
import os
from datetime import datetime
import uuid
import openai
from dotenv import load_dotenv
import numpy as np
from collections import Counter
import requests

# Load environment variables
load_dotenv()

# Initialize OpenAI
openai.api_key = os.getenv('OPENAI_API_KEY', 'your-openai-api-key-here')

app = Flask(__name__)
app.secret_key = 'your-secret-key-change-this-in-production'

# Simple file-based database (replace with real database in production)
DB_FILE = 'users.json'

def load_users():
    try:
        with open(DB_FILE, 'r') as f:
            return json.load(f)
    except FileNotFoundError:
        return {}

def save_users(users):
    with open(DB_FILE, 'w') as f:
        json.dump(users, f, indent=2)

# ---------------------- AUTHENTICATION DECORATOR ----------------------
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_email' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# ---------------------- DATABASE FUNCTIONS ----------------------
def get_user_data(email):
    users = load_users()
    return users.get(email)

def save_user_data(email, user_data):
    users = load_users()
    users[email] = user_data
    save_users(users)
    return True

def save_user_interview_session(email, session_data):
    users = load_users()
    if email not in users:
        return None
    
    if 'sessions' not in users[email]:
        users[email]['sessions'] = []
    
    session_id = str(uuid.uuid4())
    session_data['session_id'] = session_id
    users[email]['sessions'].insert(0, session_data)  # Add to beginning
    
    # Keep only last 20 sessions
    users[email]['sessions'] = users[email]['sessions'][:20]
    
    save_users(users)
    return session_id

def get_user_sessions(email, limit=5):
    users = load_users()
    user_data = users.get(email, {})
    sessions = user_data.get('sessions', [])
    return sessions[:limit]

# ---------------------- BASIC RESUME PARSING ----------------------
def extract_text_from_pdf_file(file_storage):
    """Enhanced PDF text extraction with better error handling"""
    text = ""
    
    try:
        # Reset stream position
        file_storage.stream.seek(0)
        pdf_reader = PyPDF2.PdfReader(file_storage.stream)
        
        for page_num, page in enumerate(pdf_reader.pages):
            try:
                page_text = page.extract_text()
                if page_text and page_text.strip():
                    text += page_text + "\n"
            except Exception as e:
                print(f"❌ Error extracting text from page {page_num}: {e}")
                continue
                
    except Exception as e:
        print(f"❌ PDF processing error: {e}")
        return ""
    
    return text.strip()

def looks_like_resume(text):
    """Improved resume detection with better patterns"""
    if not text or len(text) < 50:  # Reduced minimum text length
        return False
    
    score = 0
    headings = ['education','experience','projects','skills','certification',
                'objective','summary','work experience','technical skills',
                'employment','professional','work history']
    
    for h in headings:
        if re.search(r'\b' + re.escape(h) + r'\b', text, re.I):
            score += 1
    
    # Contact info detection - more flexible
    if re.search(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b', text):
        score += 1
    
    # Phone number detection (more flexible patterns)
    phone_patterns = [
        r'(\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}',
        r'\b\d{3}[-.\s]?\d{3}[-.\s]?\d{4}\b',
        r'\b\d{10}\b',
        r'\b\(\d{3}\)\s*\d{3}[-.\s]?\d{4}\b'
    ]
    
    for pattern in phone_patterns:
        if re.search(pattern, text):
            score += 1
            break
    
    # Check for common resume phrases
    resume_phrases = ['resume', 'cv', 'curriculum vitae', 'work history', 'professional experience']
    for phrase in resume_phrases:
        if phrase in text.lower():
            score += 0.5
    
    return score >= 2  # Lower threshold for better detection

# ---------------------- SIMPLIFIED RESUME ANALYSIS ----------------------
def analyze_resume_basic(text, target_role="Software Engineer"):
    """Simplified resume analysis that won't crash"""
    
    # Basic analysis structure
    analysis = {
        'ats_score': 0,
        'category_scores': {},
        'keyword_analysis': {'skills': []},
        'section_analysis': {},
        'improvement_recommendations': [],
        'skill_gap_analysis': {},
        'readability_score': 0,
        'industry_alignment': 0,
        'detailed_feedback': []
    }
    
    try:
        # Extract basic resume data
        resume_data = extract_basic_resume_data(text)
        
        # Calculate basic ATS score
        ats_score = calculate_basic_ats_score(resume_data, target_role)
        analysis['ats_score'] = ats_score
        
        # Extract skills
        skills = extract_basic_skills(text)
        analysis['keyword_analysis']['skills'] = skills
        
        # Generate basic feedback
        analysis['detailed_feedback'] = generate_basic_feedback(ats_score, skills, resume_data)
        analysis['improvement_recommendations'] = generate_basic_recommendations(ats_score, skills, resume_data)
        
        # Basic metrics
        analysis['category_scores'] = {
            'contact': min(len(resume_data['contact_info']) * 3, 15),
            'sections': min(len([s for s in resume_data['sections'] if resume_data['sections'][s]]) * 4, 25),
            'keywords': min(len(skills) * 2, 30),
            'experience': min(len(resume_data['experience']) * 4, 20),
            'readability': 5
        }
        
    except Exception as e:
        print(f"❌ Error in basic resume analysis: {e}")
        # Return minimal analysis
        analysis['ats_score'] = 50
        analysis['detailed_feedback'] = ["Basic analysis completed. Some features may be limited."]
        analysis['improvement_recommendations'] = ["Ensure your resume has clear sections for Education, Experience, and Skills."]
    
    return analysis

def extract_basic_resume_data(text):
    """Extract basic resume data without complex parsing"""
    data = {
        'contact_info': extract_contact_info_basic(text),
        'sections': extract_basic_sections(text),
        'education': extract_education_basic(text),
        'experience': extract_experience_basic(text),
        'projects': extract_projects_basic(text),
        'skills': []
    }
    return data

def extract_contact_info_basic(text):
    """Basic contact info extraction"""
    contact = {}
    
    # Email
    email_match = re.search(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b', text)
    if email_match:
        contact['email'] = email_match.group()
    
    # Phone
    phone_match = re.search(r'(\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}', text)
    if phone_match:
        contact['phone'] = phone_match.group()
    
    return contact

def extract_basic_sections(text):
    """Basic section detection"""
    sections = {
        'summary': '',
        'education': '',
        'experience': '',
        'skills': '',
        'projects': ''
    }
    
    lines = text.split('\n')
    current_section = 'header'
    
    for line in lines:
        line = line.strip().lower()
        
        if 'education' in line:
            current_section = 'education'
        elif 'experience' in line or 'work' in line:
            current_section = 'experience'
        elif 'skill' in line:
            current_section = 'skills'
        elif 'project' in line:
            current_section = 'projects'
        elif 'summary' in line or 'objective' in line:
            current_section = 'summary'
        else:
            if line and current_section in sections:
                sections[current_section] += line + '\n'
    
    return sections

def extract_education_basic(text):
    """Basic education extraction"""
    education = []
    
    # Look for education patterns
    edu_patterns = [
        r'(?i)(bachelor|b\.?s|b\.?a|master|m\.?s|m\.?a|phd|doctorate).*?(\d{4})',
        r'(?i)(university|college|institute).*?(\d{4})'
    ]
    
    for pattern in edu_patterns:
        matches = re.finditer(pattern, text)
        for match in matches:
            education.append(match.group().strip())
    
    return education[:3]  # Return max 3 entries

def extract_experience_basic(text):
    """Basic experience extraction"""
    experience = []
    
    # Look for date patterns that might indicate experience
    date_patterns = [
        r'\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* \d{4}',
        r'\b\d{4}[-–—]\s*(?:\d{4}|Present|Current)',
        r'\b\d{1,2}/\d{4}'
    ]
    
    lines = text.split('\n')
    for i, line in enumerate(lines):
        for pattern in date_patterns:
            if re.search(pattern, line, re.IGNORECASE):
                # Get context around the date
                context = ' '.join(lines[max(0, i-1):min(len(lines), i+2)])
                if len(context) > 20:
                    experience.append(context[:200])
                break
    
    return experience[:4]  # Return max 4 entries

def extract_projects_basic(text):
    """Basic project extraction"""
    projects = []
    
    # Look for project indicators
    project_indicators = ['project', 'developed', 'created', 'built', 'implemented']
    
    lines = text.split('\n')
    for line in lines:
        line_lower = line.lower()
        if any(indicator in line_lower for indicator in project_indicators):
            if len(line.strip()) > 20:
                projects.append(line.strip()[:150])
    
    return projects[:3]  # Return max 3 entries

def extract_basic_skills(text):
    """Basic skill extraction"""
    skills = set()
    
    # Common skills database
    common_skills = [
        'python', 'java', 'javascript', 'typescript', 'c++', 'c#', 'go', 'rust', 'swift', 'kotlin',
        'react', 'angular', 'vue', 'django', 'flask', 'spring', 'express', 'laravel', 'asp.net',
        'mysql', 'postgresql', 'mongodb', 'redis', 'oracle', 'sqlite', 'cassandra',
        'aws', 'azure', 'gcp', 'docker', 'kubernetes', 'jenkins', 'terraform',
        'pandas', 'numpy', 'tensorflow', 'pytorch', 'scikit-learn', 'matplotlib',
        'git', 'github', 'gitlab', 'jira', 'confluence', 'vscode', 'intellij'
    ]
    
    # Extract from text
    for skill in common_skills:
        if re.search(r'\b' + re.escape(skill) + r'\b', text, re.I):
            skills.add(skill.title())
    
    return list(skills)[:15]  # Return max 15 skills

def calculate_basic_ats_score(resume_data, target_role):
    """Calculate basic ATS score"""
    score = 0
    
    # Contact info (15 points)
    if resume_data['contact_info'].get('email'):
        score += 5
    if resume_data['contact_info'].get('phone'):
        score += 5
    
    # Sections (25 points)
    filled_sections = len([s for s in resume_data['sections'] if resume_data['sections'][s].strip()])
    score += min(filled_sections * 5, 25)
    
    # Skills (30 points)
    skills_count = len(extract_basic_skills(str(resume_data)))
    score += min(skills_count * 2, 30)
    
    # Experience (20 points)
    exp_count = len(resume_data['experience'])
    score += min(exp_count * 5, 20)
    
    # Readability (10 points)
    score += 5
    
    return min(score, 100)

def generate_basic_feedback(ats_score, skills, resume_data):
    """Generate basic feedback"""
    feedback = []
    
    if ats_score >= 80:
        feedback.append("✅ Good resume structure and content")
    elif ats_score >= 60:
        feedback.append("⚠️ Resume needs some improvements")
    else:
        feedback.append("❌ Significant improvements needed")
    
    if len(skills) < 5:
        feedback.append("❌ Add more technical skills")
    else:
        feedback.append("✅ Good variety of skills")
    
    if len(resume_data['experience']) < 1:
        feedback.append("❌ Add more work experience details")
    
    return feedback

def generate_basic_recommendations(ats_score, skills, resume_data):
    """Generate basic recommendations"""
    recommendations = []
    
    recommendations.append("• Use clear section headings (Education, Experience, Skills)")
    recommendations.append("• Include quantifiable achievements in experience")
    recommendations.append("• Add relevant technical skills for your target role")
    
    if len(skills) < 8:
        recommendations.append("• Consider adding more programming languages or tools")
    
    if len(resume_data['experience']) < 2:
        recommendations.append("• Include project experience if work experience is limited")
    
    return recommendations

# ---------------------- AI QUESTION GENERATION ----------------------
def generate_ai_questions_simple(resume_data, skills, job_role="Software Engineer"):
    """Simple question generation without OpenAI dependency"""
    
    questions = []
    
    # Always include these basic questions
    questions.append("Can you walk me through your resume and highlight your most relevant experiences?")
    questions.append("What motivated you to apply for this position?")
    
    # Role-specific questions
    role_questions = {
        'Software Engineer': [
            "Can you describe a challenging technical problem you solved recently?",
            "How do you approach code review and ensuring code quality?",
            "What's your experience with version control systems like Git?"
        ],
        'Data Scientist': [
            "Can you walk me through a data analysis project you worked on?",
            "How do you validate your machine learning models?",
            "What's your experience with data visualization tools?"
        ],
        'Frontend Developer': [
            "How do you ensure your web applications are responsive and accessible?",
            "Can you describe your experience with modern JavaScript frameworks?",
            "What's your approach to optimizing web performance?"
        ],
        'Backend Developer': [
            "How do you design and implement RESTful APIs?",
            "What's your experience with database design and optimization?",
            "How do you handle security concerns in your applications?"
        ]
    }
    
    # Add role-specific questions
    default_questions = [
        "How do you handle tight deadlines or competing priorities?",
        "Can you describe a time you had to learn a new technology quickly?",
        "What's your approach to collaborating with team members?"
    ]
    
    questions.extend(role_questions.get(job_role, default_questions))
    
    # Add skill-specific questions
    technical_skills = [s for s in skills if any(tech in s.lower() for tech in 
                      ['python', 'java', 'javascript', 'react', 'node', 'sql', 'aws'])]
    
    for skill in technical_skills[:3]:
        questions.append(f"Can you tell me about your experience with {skill}?")
    
    # Behavioral questions
    questions.extend([
        "Tell me about a time you faced a significant challenge at work and how you overcame it.",
        "Describe a project where you had to collaborate with others. What was your role?",
        "How do you stay updated with the latest developments in your field?"
    ])
    
    return questions[:12]  # Return max 12 questions

# ---------------------- ANSWER EVALUATION FUNCTIONS ----------------------
def evaluate_answer_contextual(question, answer):
    """Enhanced evaluation with contextual feedback based on question type"""
    ans = (answer or "").strip()
    if len(ans) == 0:
        return "I couldn't hear an answer. It's important to speak clearly and confidently. Let's try that again.", 0.0

    if "tell me about yourself" in question.lower() or "walk me through" in question.lower():
        return evaluate_self_introduction(answer)
    elif "experience with" in question.lower() or any(tech in question.lower() for tech in ['python', 'java', 'javascript', 'react', 'sql']):
        return evaluate_technical_experience(question, answer)
    elif "project" in question.lower():
        return evaluate_project_experience(answer)
    elif "challenging" in question.lower() or "problem" in question.lower():
        return evaluate_star_response(answer)
    elif "team" in question.lower() or "collaborat" in question.lower():
        return evaluate_behavioral_team(answer)
    else:
        return evaluate_general_answer(question, answer)

def evaluate_self_introduction(answer):
    words = answer.split()
    word_count = len(words)
    
    has_past = any(word in answer.lower() for word in ['worked', 'experience', 'background', 'studied'])
    has_present = any(word in answer.lower() for word in ['currently', 'now', 'present', 'focus'])
    has_future = any(word in answer.lower() for word in ['goal', 'future', 'aspire', 'want to'])
    
    structure_score = 0.0
    if has_past and has_present:
        structure_score = 0.8
        if has_future:
            structure_score = 1.0
    
    content_score = 0.0
    professional_terms = sum(1 for word in ['experience', 'skills', 'project', 'role', 'responsibilities', 
                                          'achieved', 'developed', 'managed'] if word in answer.lower())
    content_score = min(1.0, professional_terms * 0.2)
    
    clarity_score = 0.0
    if word_count >= 50 and word_count <= 150:
        clarity_score = 0.8
    elif word_count > 150:
        clarity_score = 0.6
    elif word_count >= 30:
        clarity_score = 0.7
    
    final_score = (structure_score * 0.4 + content_score * 0.3 + clarity_score * 0.3)
    
    feedback = "Self-introduction feedback:\n"
    if structure_score >= 0.8:
        feedback += "✅ Excellent structure covering past, present, and future\n"
    elif structure_score >= 0.6:
        feedback += "⚠️ Good structure, but consider adding more about your future goals\n"
    else:
        feedback += "❌ Structure needs improvement. Follow: Past experience → Current role → Future goals\n"
    
    if content_score >= 0.6:
        feedback += "✅ Good use of professional terminology and specific examples\n"
    else:
        feedback += "❌ Include more specific skills, projects, or achievements\n"
    
    if clarity_score >= 0.7:
        feedback += "✅ Appropriate length and clear delivery\n"
    else:
        feedback += "❌ " + ("Answer is too brief" if word_count < 50 else "Answer is too long") + "\n"
    
    return feedback, final_score

def evaluate_technical_experience(question, answer):
    words = answer.split()
    word_count = len(words)
    
    has_example = any(indicator in answer.lower() for indicator in 
                     ['project', 'built', 'developed', 'created', 'implemented'])
    has_impact = any(indicator in answer.lower() for indicator in
                    ['improved', 'increased', 'reduced', 'saved', 'achieved'])
    
    example_score = 0.0
    if has_example and has_impact:
        example_score = 1.0
    elif has_example:
        example_score = 0.7
    
    technical_terms = len([w for w in words if len(w) > 8 and w.isalpha()])
    depth_score = min(1.0, technical_terms * 0.1)
    
    final_score = (example_score * 0.7 + depth_score * 0.3)
    
    feedback = "Technical experience feedback:\n"
    if example_score >= 0.7:
        feedback += "✅ Great job providing specific examples and impact\n"
    else:
        feedback += "❌ Include a specific project or example where you used this skill\n"
    
    if depth_score >= 0.5:
        feedback += "✅ Good technical depth in your explanation\n"
    else:
        feedback += "❌ Add more technical details about how you used this skill\n"
    
    return feedback, final_score

def evaluate_project_experience(answer):
    words = answer.split()
    word_count = len(words)
    
    has_role = any(term in answer.lower() for term in ['role', 'responsible', 'tasked', 'duties'])
    has_tech = any(term in answer.lower() for term in ['technology', 'framework', 'language', 'tool'])
    has_challenge = any(term in answer.lower() for term in ['challenge', 'problem', 'issue', 'difficult'])
    has_result = any(term in answer.lower() for term in ['result', 'outcome', 'impact', 'achieved'])
    
    component_count = sum([has_role, has_tech, has_challenge, has_result])
    structure_score = component_count * 0.25
    
    final_score = structure_score
    
    feedback = "Project experience feedback:\n"
    if structure_score >= 0.75:
        feedback += "✅ Excellent project description covering all key aspects\n"
    elif structure_score >= 0.5:
        feedback += "⚠️ Good structure, but missing some key details\n"
    else:
        feedback += "❌ Structure needs work. Cover: Your role → Technologies → Challenges → Results\n"
    
    return feedback, final_score

def evaluate_star_response(answer):
    situation = any(term in answer.lower() for term in ['situation', 'context', 'scenario', 'when'])
    task = any(term in answer.lower() for term in ['task', 'goal', 'objective', 'needed'])
    action = any(term in answer.lower() for term in ['action', 'did', 'implemented', 'created', 'developed'])
    result = any(term in answer.lower() for term in ['result', 'outcome', 'impact', 'achieved'])
    
    star_components = sum([situation, task, action, result])
    star_score = star_components * 0.25
    
    final_score = star_score
    
    feedback = "STAR method feedback:\n"
    if star_score == 1.0:
        feedback += "✅ Perfect STAR structure with all components\n"
    else:
        feedback += "❌ STAR structure incomplete. Remember:\n"
        if not situation: feedback += "  - Describe the Situation/context\n"
        if not task: feedback += "  - Explain the Task/objective\n"
        if not action: feedback += "  - Detail your specific Actions\n"
        if not result: feedback += "  - Share the Results/outcome\n"
    
    return feedback, final_score

def evaluate_behavioral_team(answer):
    words = answer.split()
    
    collaborative_terms = sum(1 for term in ['we', 'team', 'together', 'collaborat', 'discuss', 'listen', 'understand'] 
                           if term in answer.lower())
    collaboration_score = min(1.0, collaborative_terms * 0.2)
    
    has_approach = any(approach in answer.lower() for approach in 
                      ['communicat', 'discuss', 'meeting', 'understand', 'perspective', 'compromise'])
    approach_score = 1.0 if has_approach else 0.3
    
    positive_outcome = any(term in answer.lower() for term in ['resolved', 'improved', 'better', 'strengthen', 'learned'])
    outcome_score = 1.0 if positive_outcome else 0.5
    
    final_score = (collaboration_score * 0.4 + approach_score * 0.3 + outcome_score * 0.3)
    
    feedback = "Behavioral/team feedback:\n"
    if collaboration_score >= 0.6:
        feedback += "✅ Good use of collaborative language\n"
    else:
        feedback += "❌ Emphasize more team-oriented approach\n"
    
    if approach_score >= 0.8:
        feedback += "✅ Appropriate conflict resolution approach\n"
    else:
        feedback += "❌ Focus more on communication and understanding\n"
    
    if outcome_score >= 0.8:
        feedback += "✅ Positive outcome and learning demonstrated\n"
    else:
        feedback += "❌ Highlight what was learned or improved\n"
    
    return feedback, final_score

def evaluate_general_answer(question, answer):
    words = answer.split()
    word_count = len(words)
    
    if word_count < 20:
        return "Your answer is quite brief. Try to provide more detail and context.", 0.3
    elif word_count < 50:
        return "Good start, but consider expanding with more specific examples.", 0.6
    else:
        return "Well-structured answer with good detail. Make sure to stay focused on the question.", 0.8

def calculate_user_progress(sessions):
    if not sessions:
        return {
            'communication': 25,
            'technical': 25,
            'problem_solving': 25,
            'confidence': 25
        }
    
    comm_scores = []
    tech_scores = []
    problem_scores = []
    confidence_scores = []
    
    for session in sessions:
        for qa in session.get('qa_pairs', []):
            score = qa.get('score', 0)
            question = qa.get('question', '').lower()
            
            if any(term in question for term in ['tell me about', 'team', 'work', 'communicat']):
                comm_scores.append(score)
            elif any(term in question for term in ['experience with', 'technical', 'skill', 'project']):
                tech_scores.append(score)
            elif any(term in question for term in ['problem', 'challenge', 'solve', 'star']):
                problem_scores.append(score)
            elif any(term in question for term in ['future', 'goal', 'yourself', 'why']):
                confidence_scores.append(score)
    
    progress = {
        'communication': int((sum(comm_scores) / len(comm_scores) * 100)) if comm_scores else 25,
        'technical': int((sum(tech_scores) / len(tech_scores) * 100)) if tech_scores else 25,
        'problem_solving': int((sum(problem_scores) / len(problem_scores) * 100)) if problem_scores else 25,
        'confidence': int((sum(confidence_scores) / len(confidence_scores) * 100)) if confidence_scores else 25
    }
    
    return progress

# ---------------------- HTML TEMPLATES ----------------------
# [ALL HTML TEMPLATES REMAIN EXACTLY THE SAME AS BEFORE]
# LOGIN_HTML, DASHBOARD_HTML, UPLOAD_HTML, INTERVIEW_HTML
# ... (Include all the exact same HTML templates from the previous code)

LOGIN_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Login - AI Resume Interviewer</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');
        
        body {
            font-family: 'Inter', sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            display: flex;
            align-items: center;
            justify-content: center;
        }
        
        .login-card {
            background: white;
            border-radius: 20px;
            box-shadow: 0 20px 40px rgba(0, 0, 0, 0.1);
            overflow: hidden;
            width: 100%;
            max-width: 400px;
        }
        
        .gradient-bg {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        }
        
        .card-hover {
            transition: all 0.3s ease;
        }
        
        .card-hover:hover {
            transform: translateY(-5px);
            box-shadow: 0 25px 50px -12px rgba(0, 0, 0, 0.25);
        }
        
        .fade-in {
            animation: fadeIn 0.5s ease-in;
        }
        
        @keyframes fadeIn {
            from { opacity: 0; transform: translateY(20px); }
            to { opacity: 1; transform: translateY(0); }
        }
        
        .input-field {
            transition: all 0.3s ease;
            border: 2px solid #e2e8f0;
        }
        
        .input-field:focus {
            border-color: #667eea;
            box-shadow: 0 0 0 3px rgba(102, 126, 234, 0.1);
        }
    </style>
</head>
<body class="antialiased">
    <div class="login-card card-hover fade-in">
        <!-- Header -->
        <div class="gradient-bg text-white p-8 text-center">
            <div class="w-20 h-20 bg-white/20 rounded-full flex items-center justify-center mx-auto mb-4">
                <i class="fas fa-user-tie text-3xl text-white"></i>
            </div>
            <h1 class="text-3xl font-bold mb-2">AI Resume Interviewer</h1>
            <p class="text-white/90">Sign in to practice mock interviews</p>
        </div>
        
        <!-- Login Form -->
        <div class="p-8">
            <form id="login-form">
                <div class="mb-6">
                    <label for="email" class="block text-gray-700 text-sm font-medium mb-2">Email Address</label>
                    <div class="relative">
                        <div class="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                            <i class="fas fa-envelope text-gray-400"></i>
                        </div>
                        <input type="email" id="email" name="email" required 
                               class="input-field w-full pl-10 pr-4 py-3 rounded-lg focus:outline-none"
                               placeholder="Enter your email">
                    </div>
                </div>
                
                <div class="mb-6">
                    <label for="password" class="block text-gray-700 text-sm font-medium mb-2">Password</label>
                    <div class="relative">
                        <div class="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                            <i class="fas fa-lock text-gray-400"></i>
                        </div>
                        <input type="password" id="password" name="password" required 
                               class="input-field w-full pl-10 pr-4 py-3 rounded-lg focus:outline-none"
                               placeholder="Enter your password">
                    </div>
                </div>
                
                <div class="flex items-center justify-between mb-6">
                    <label class="flex items-center">
                        <input type="checkbox" class="h-4 w-4 text-blue-600 focus:ring-blue-500 border-gray-300 rounded">
                        <span class="ml-2 text-sm text-gray-600">Remember me</span>
                    </label>
                    <a href="#" class="text-sm text-blue-600 hover:text-blue-800">Forgot password?</a>
                </div>
                
                <button type="submit" 
                        class="w-full bg-gradient-to-r from-blue-600 to-purple-600 text-white py-3 rounded-lg font-medium hover:from-blue-700 hover:to-purple-700 transition-all duration-300 transform hover:scale-105 shadow-lg">
                    <i class="fas fa-sign-in-alt mr-2"></i> Sign In
                </button>
            </form>
            
            <!-- Demo Credentials -->
            <div class="mt-6 p-4 bg-gray-50 rounded-lg">
                <p class="text-sm text-gray-600 text-center">
                    <strong>Demo Access:</strong><br>
                    Email: demo@example.com<br>
                    Password: password123
                </p>
            </div>
            
            <!-- Sign Up Link -->
            <div class="mt-6 text-center">
                <p class="text-gray-600">
                    Don't have an account? 
                    <a href="#" id="signup-link" class="text-blue-600 hover:text-blue-800 font-medium">Sign up here</a>
                </p>
            </div>
        </div>
    </div>

    <!-- Sign Up Modal -->
    <div id="signup-modal" class="hidden fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center p-4 z-50">
        <div class="login-card card-hover fade-in w-full max-w-md">
            <div class="gradient-bg text-white p-6 text-center">
                <h2 class="text-2xl font-bold">Create Account</h2>
            </div>
            <div class="p-6">
                <form id="signup-form">
                    <div class="mb-4">
                        <label for="signup-name" class="block text-gray-700 text-sm font-medium mb-2">Full Name</label>
                        <input type="text" id="signup-name" name="name" required 
                               class="input-field w-full px-4 py-3 rounded-lg focus:outline-none"
                               placeholder="Enter your full name">
                    </div>
                    
                    <div class="mb-4">
                        <label for="signup-email" class="block text-gray-700 text-sm font-medium mb-2">Email Address</label>
                        <input type="email" id="signup-email" name="email" required 
                               class="input-field w-full px-4 py-3 rounded-lg focus:outline-none"
                               placeholder="Enter your email">
                    </div>
                    
                    <div class="mb-6">
                        <label for="signup-password" class="block text-gray-700 text-sm font-medium mb-2">Password</label>
                        <input type="password" id="signup-password" name="password" required 
                               class="input-field w-full px-4 py-3 rounded-lg focus:outline-none"
                               placeholder="Create a password">
                    </div>
                    
                    <div class="flex gap-3">
                        <button type="button" id="cancel-signup" 
                                class="flex-1 bg-gray-500 text-white py-3 rounded-lg font-medium hover:bg-gray-600 transition-colors duration-300">
                            Cancel
                        </button>
                        <button type="submit" 
                                class="flex-1 bg-gradient-to-r from-blue-600 to-purple-600 text-white py-3 rounded-lg font-medium hover:from-blue-700 hover:to-purple-700 transition-all duration-300">
                            Sign Up
                        </button>
                    </div>
                </form>
            </div>
        </div>
    </div>

    <script>
    document.addEventListener('DOMContentLoaded', function() {
        const loginForm = document.getElementById('login-form');
        const signupForm = document.getElementById('signup-form');
        const signupLink = document.getElementById('signup-link');
        const signupModal = document.getElementById('signup-modal');
        const cancelSignup = document.getElementById('cancel-signup');
        
        // Show signup modal
        signupLink.addEventListener('click', function(e) {
            e.preventDefault();
            signupModal.classList.remove('hidden');
        });
        
        // Hide signup modal
        cancelSignup.addEventListener('click', function() {
            signupModal.classList.add('hidden');
        });
        
        // Handle login form submission
        loginForm.addEventListener('submit', async function(e) {
            e.preventDefault();
            
            const email = document.getElementById('email').value;
            const password = document.getElementById('password').value;
            
            const submitBtn = loginForm.querySelector('button[type="submit"]');
            const originalText = submitBtn.innerHTML;
            submitBtn.innerHTML = '<i class="fas fa-spinner fa-spin mr-2"></i> Signing In...';
            submitBtn.disabled = true;
            
            try {
                const response = await fetch('/login', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                    },
                    body: JSON.stringify({ email, password })
                });
                
                const data = await response.json();
                
                if (data.success) {
                    window.location.href = '/dashboard';
                } else {
                    alert(data.message || 'Login failed. Please check your credentials.');
                }
            } catch (error) {
                alert('An error occurred. Please try again.');
            } finally {
                submitBtn.innerHTML = originalText;
                submitBtn.disabled = false;
            }
        });
        
        // Handle signup form submission
        signupForm.addEventListener('submit', async function(e) {
            e.preventDefault();
            
            const name = document.getElementById('signup-name').value;
            const email = document.getElementById('signup-email').value;
            const password = document.getElementById('signup-password').value;
            
            const submitBtn = signupForm.querySelector('button[type="submit"]');
            const originalText = submitBtn.innerHTML;
            submitBtn.innerHTML = '<i class="fas fa-spinner fa-spin mr-2"></i> Creating Account...';
            submitBtn.disabled = true;
            
            try {
                const response = await fetch('/signup', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                    },
                    body: JSON.stringify({ name, email, password })
                });
                
                const data = await response.json();
                
                if (data.success) {
                    alert('Account created successfully! You can now login.');
                    signupModal.classList.add('hidden');
                    signupForm.reset();
                } else {
                    alert(data.message || 'Signup failed. Please try again.');
                }
            } catch (error) {
                alert('An error occurred. Please try again.');
            } finally {
                submitBtn.innerHTML = originalText;
                submitBtn.disabled = false;
            }
        });
    });
    </script>
</body>
</html>
"""

DASHBOARD_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Dashboard - AI Resume Interviewer</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');
        
        body {
            font-family: 'Inter', sans-serif;
            background: linear-gradient(135deg, #f8fafc 0%, #e2e8f0 100%);
            min-height: 100vh;
        }
        
        .gradient-bg {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        }
        
        .card-hover {
            transition: all 0.3s ease;
            box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1);
        }
        
        .card-hover:hover {
            transform: translateY(-5px);
            box-shadow: 0 20px 25px -5px rgba(0, 0, 0, 0.1), 0 10px 10px -5px rgba(0, 0, 0, 0.04);
        }
        
        .fade-in {
            animation: fadeIn 0.5s ease-in;
        }
        
        @keyframes fadeIn {
            from { opacity: 0; transform: translateY(20px); }
            to { opacity: 1; transform: translateY(0); }
        }

        .skill-bar {
            transition: width 1s ease-in-out;
        }
    </style>
</head>
<body class="antialiased">
    <!-- Header -->
    <header class="gradient-bg text-white">
        <div class="container mx-auto px-4 py-6">
            <div class="flex justify-between items-center">
                <h1 class="text-3xl font-bold">AI Resume Interviewer</h1>
                <div class="flex items-center gap-4">
                    <span class="text-white/90" id="user-email">user@example.com</span>
                    <button id="logout-btn" class="bg-white/20 text-white px-4 py-2 rounded-lg hover:bg-white/30 transition-colors duration-300">
                        <i class="fas fa-sign-out-alt mr-2"></i>Logout
                    </button>
                </div>
            </div>
        </div>
    </header>

    <!-- Main Content -->
    <main class="container mx-auto px-4 py-12 max-w-6xl">
        <!-- Welcome Section -->
        <section class="mb-12 fade-in">
            <div class="bg-white rounded-2xl shadow-xl p-8 text-center">
                <div class="w-24 h-24 bg-blue-100 rounded-full flex items-center justify-center mx-auto mb-6">
                    <i class="fas fa-user-tie text-4xl text-blue-600"></i>
                </div>
                <h2 class="text-3xl font-bold text-gray-800 mb-4">Ready for Your Mock Interview?</h2>
                <p class="text-gray-600 text-lg mb-6">Upload your resume and practice with AI-generated questions tailored to your experience.</p>
                <button id="start-interview-btn" class="bg-gradient-to-r from-blue-600 to-purple-600 text-white px-8 py-4 rounded-xl font-medium hover:from-blue-700 hover:to-purple-700 transition-all duration-300 transform hover:scale-105 shadow-lg text-lg">
                    <i class="fas fa-play mr-2"></i> Start New Interview
                </button>
            </div>
        </section>

        <!-- Progress Overview -->
        <section class="mb-12 fade-in">
            <h3 class="text-2xl font-bold text-gray-800 mb-6">Your Progress Overview</h3>
            <div class="grid grid-cols-1 md:grid-cols-2 gap-8">
                <!-- Skills Progress -->
                <div class="bg-white rounded-2xl shadow-lg p-6">
                    <h4 class="text-xl font-semibold mb-4">Skill Development</h4>
                    <div id="skills-progress">
                        <div class="mb-4">
                            <div class="flex justify-between mb-1">
                                <span class="text-sm font-medium">Communication</span>
                                <span class="text-sm text-gray-500" id="comm-score">0%</span>
                            </div>
                            <div class="w-full bg-gray-200 rounded-full h-2">
                                <div class="bg-blue-600 h-2 rounded-full skill-bar" id="comm-bar" style="width: 0%"></div>
                            </div>
                        </div>
                        <div class="mb-4">
                            <div class="flex justify-between mb-1">
                                <span class="text-sm font-medium">Technical Knowledge</span>
                                <span class="text-sm text-gray-500" id="tech-score">0%</span>
                            </div>
                            <div class="w-full bg-gray-200 rounded-full h-2">
                                <div class="bg-green-600 h-2 rounded-full skill-bar" id="tech-bar" style="width: 0%"></div>
                            </div>
                        </div>
                        <div class="mb-4">
                            <div class="flex justify-between mb-1">
                                <span class="text-sm font-medium">Problem Solving</span>
                                <span class="text-sm text-gray-500" id="problem-score">0%</span>
                            </div>
                            <div class="w-full bg-gray-200 rounded-full h-2">
                                <div class="bg-purple-600 h-2 rounded-full skill-bar" id="problem-bar" style="width: 0%"></div>
                            </div>
                        </div>
                        <div class="mb-4">
                            <div class="flex justify-between mb-1">
                                <span class="text-sm font-medium">Confidence</span>
                                <span class="text-sm text-gray-500" id="conf-score">0%</span>
                            </div>
                            <div class="w-full bg-gray-200 rounded-full h-2">
                                <div class="bg-orange-600 h-2 rounded-full skill-bar" id="conf-bar" style="width: 0%"></div>
                            </div>
                        </div>
                    </div>
                </div>

                <!-- Recent Performance -->
                <div class="bg-white rounded-2xl shadow-lg p-6">
                    <h4 class="text-xl font-semibold mb-4">Recent Performance</h4>
                    <div id="performance-stats">
                        <div class="grid grid-cols-2 gap-4 mb-4">
                            <div class="text-center p-4 bg-blue-50 rounded-lg">
                                <div class="text-2xl font-bold text-blue-600" id="avg-score">0.0</div>
                                <div class="text-sm text-gray-600">Average Score</div>
                            </div>
                            <div class="text-center p-4 bg-green-50 rounded-lg">
                                <div class="text-2xl font-bold text-green-600" id="sessions-count">0</div>
                                <div class="text-sm text-gray-600">Sessions Completed</div>
                            </div>
                        </div>
                        <div class="text-center p-4 bg-purple-50 rounded-lg">
                            <div class="text-2xl font-bold text-purple-600" id="improvement">0%</div>
                            <div class="text-sm text-gray-600">Overall Improvement</div>
                        </div>
                    </div>
                </div>
            </div>
        </section>

        <!-- ATS Resume Analysis -->
        <section class="mb-12 fade-in" id="ats-section">
            <h3 class="text-2xl font-bold text-gray-800 mb-6">Resume ATS Analysis</h3>
            <div class="bg-white rounded-2xl shadow-lg p-6">
                <div class="grid grid-cols-1 md:grid-cols-4 gap-6 mb-6">
                    <div class="text-center p-4 bg-blue-50 rounded-lg">
                        <div class="text-2xl font-bold text-blue-600" id="ats-score">0</div>
                        <div class="text-sm text-gray-600">ATS Score</div>
                    </div>
                    <div class="text-center p-4 bg-green-50 rounded-lg">
                        <div class="text-2xl font-bold text-green-600" id="skills-count">0</div>
                        <div class="text-sm text-gray-600">Skills Identified</div>
                    </div>
                    <div class="text-center p-4 bg-purple-50 rounded-lg">
                        <div class="text-2xl font-bold text-purple-600" id="experience-count">0</div>
                        <div class="text-sm text-gray-600">Experience Items</div>
                    </div>
                    <div class="text-center p-4 bg-orange-50 rounded-lg">
                        <div class="text-2xl font-bold text-orange-600" id="projects-count">0</div>
                        <div class="text-sm text-gray-600">Projects</div>
                    </div>
                </div>
                <div id="ats-feedback" class="space-y-2 mb-4">
                    <!-- ATS feedback will be loaded here -->
                </div>
                <div id="ats-suggestions" class="space-y-2">
                    <!-- Improvement suggestions will be loaded here -->
                </div>
                <div class="mt-4 text-center">
                    <button onclick="window.location.href='/upload'" class="bg-blue-600 text-white px-6 py-2 rounded-lg hover:bg-blue-700 transition-colors duration-300">
                        <i class="fas fa-sync-alt mr-2"></i> Re-analyze Resume
                    </button>
                </div>
            </div>
        </section>

        <!-- Recent Activity -->
        <section class="mb-12 fade-in">
            <h3 class="text-2xl font-bold text-gray-800 mb-6">Recent Interview Sessions</h3>
            <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6" id="sessions-container">
                <!-- Sessions will be loaded here -->
            </div>
        </section>
    </main>

    <footer class="bg-gray-800 text-white py-8 mt-12">
        <div class="container mx-auto px-4 text-center">
            <p>© 2025 AI Resume Interviewer. All rights reserved.</p>
        </div>
    </footer>

    <script>
    document.addEventListener('DOMContentLoaded', function() {
        // Get user info from session
        fetch('/get_user_info')
            .then(response => response.json())
            .then(data => {
                if (data.email) {
                    document.getElementById('user-email').textContent = data.email;
                }
            });

        // Load user progress
        loadUserProgress();
        
        // Logout functionality
        document.getElementById('logout-btn').addEventListener('click', function() {
            fetch('/logout', { method: 'POST' })
                .then(() => {
                    window.location.href = '/';
                });
        });
        
        // Start interview button
        document.getElementById('start-interview-btn').addEventListener('click', function() {
            window.location.href = '/upload';
        });
    });

    function loadUserProgress() {
        fetch('/get_user_progress')
            .then(response => response.json())
            .then(data => {
                if (data.success) {
                    updateProgressBars(data.progress);
                    updatePerformanceStats(data.stats);
                    displayRecentSessions(data.recent_sessions);
                    updateATSData(data.resume_analysis);
                }
            });
    }

    function updateProgressBars(progress) {
        // Animate progress bars
        setTimeout(() => {
            document.getElementById('comm-bar').style.width = progress.communication + '%';
            document.getElementById('comm-score').textContent = progress.communication + '%';
            
            document.getElementById('tech-bar').style.width = progress.technical + '%';
            document.getElementById('tech-score').textContent = progress.technical + '%';
            
            document.getElementById('problem-bar').style.width = progress.problem_solving + '%';
            document.getElementById('problem-score').textContent = progress.problem_solving + '%';
            
            document.getElementById('conf-bar').style.width = progress.confidence + '%';
            document.getElementById('conf-score').textContent = progress.confidence + '%';
        }, 100);
    }

    function updatePerformanceStats(stats) {
        document.getElementById('avg-score').textContent = stats.average_score.toFixed(1);
        document.getElementById('sessions-count').textContent = stats.total_sessions;
        document.getElementById('improvement').textContent = stats.improvement + '%';
    }

    function updateATSData(analysis) {
        if (!analysis || Object.keys(analysis).length === 0) {
            document.getElementById('ats-section').classList.add('hidden');
            return;
        }
        
        document.getElementById('ats-section').classList.remove('hidden');
        document.getElementById('ats-score').textContent = analysis.ats_score || 0;
        document.getElementById('skills-count').textContent = analysis.skills_count || 0;
        document.getElementById('experience-count').textContent = analysis.experience_count || 0;
        document.getElementById('projects-count').textContent = analysis.projects_count || 0;
        
        const feedbackContainer = document.getElementById('ats-feedback');
        if (analysis.detailed_feedback && analysis.detailed_feedback.length > 0) {
            feedbackContainer.innerHTML = analysis.detailed_feedback.map(item => `
                <div class="p-3 rounded-lg text-sm ${
                    item.includes('✅') || item.includes('🎉') ? 'bg-green-50 text-green-700 border border-green-200' : 
                    item.includes('⚠️') ? 'bg-yellow-50 text-yellow-700 border border-yellow-200' : 
                    'bg-red-50 text-red-700 border border-red-200'
                }">
                    ${item}
                </div>
            `).join('');
        } else if (analysis.ats_feedback && analysis.ats_feedback.length > 0) {
            feedbackContainer.innerHTML = analysis.ats_feedback.map(item => `
                <div class="p-3 rounded-lg text-sm ${
                    item.includes('✅') ? 'bg-green-50 text-green-700 border border-green-200' : 
                    item.includes('⚠️') ? 'bg-yellow-50 text-yellow-700 border border-yellow-200' : 
                    'bg-red-50 text-red-700 border border-red-200'
                }">
                    ${item}
                </div>
            `).join('');
        } else {
            feedbackContainer.innerHTML = '<p class="text-gray-500 text-center">Upload a resume to get ATS analysis feedback</p>';
        }

        const suggestionsContainer = document.getElementById('ats-suggestions');
        if (analysis.improvement_recommendations && analysis.improvement_recommendations.length > 0) {
            suggestionsContainer.innerHTML = `
                <h4 class="font-semibold text-gray-800 mb-2">Improvement Suggestions:</h4>
                ${analysis.improvement_recommendations.map(suggestion => `
                    <div class="p-2 bg-gray-50 rounded text-sm text-gray-700">${suggestion}</div>
                `).join('')}
            `;
        } else if (analysis.improvement_suggestions && analysis.improvement_suggestions.length > 0) {
            suggestionsContainer.innerHTML = `
                <h4 class="font-semibold text-gray-800 mb-2">Improvement Suggestions:</h4>
                ${analysis.improvement_suggestions.map(suggestion => `
                    <div class="p-2 bg-gray-50 rounded text-sm text-gray-700">${suggestion}</div>
                `).join('')}
            `;
        } else {
            suggestionsContainer.innerHTML = '';
        }
    }

    function displayRecentSessions(sessions) {
        const container = document.getElementById('sessions-container');
        
        if (sessions.length === 0) {
            container.innerHTML = `
                <div class="col-span-3 text-center py-8">
                    <i class="fas fa-clipboard-list text-4xl text-gray-400 mb-4"></i>
                    <p class="text-gray-600">No interview sessions yet. Start your first interview!</p>
                </div>
            `;
            return;
        }

        container.innerHTML = sessions.map(session => `
            <div class="bg-white rounded-2xl shadow-lg p-6 card-hover">
                <div class="flex items-center justify-between mb-4">
                    <span class="bg-${session.status === 'completed' ? 'green' : 'blue'}-100 text-${session.status === 'completed' ? 'green' : 'blue'}-800 text-sm font-medium px-3 py-1 rounded-full">
                        ${session.status === 'completed' ? 'Completed' : 'In Progress'}
                    </span>
                    <span class="text-gray-500 text-sm">${new Date(session.timestamp).toLocaleDateString()}</span>
                </div>
                <h4 class="text-lg font-semibold text-gray-800 mb-2">${session.title}</h4>
                <p class="text-gray-600 text-sm mb-4">${session.questions_count} questions answered</p>
                <div class="flex justify-between items-center">
                    <span class="text-yellow-500">
                        ${generateStars(session.overall_score)}
                    </span>
                    <span class="text-sm font-medium ${getScoreColor(session.overall_score)}">${session.overall_score}/10</span>
                </div>
                ${session.feedback ? `<div class="mt-3 p-2 bg-gray-50 rounded text-sm text-gray-600">${session.feedback.substring(0, 60)}...</div>` : ''}
            </div>
        `).join('');

        // Add new interview card
        container.innerHTML += `
            <div class="bg-gradient-to-br from-blue-50 to-purple-50 rounded-2xl shadow-lg p-6 card-hover border-2 border-dashed border-blue-200 flex flex-col items-center justify-center text-center">
                <div class="w-16 h-16 bg-blue-100 rounded-full flex items-center justify-center mb-4">
                    <i class="fas fa-plus text-2xl text-blue-600"></i>
                </div>
                <h4 class="text-lg font-semibold text-gray-800 mb-2">Start New Interview</h4>
                <p class="text-gray-600 text-sm mb-4">Upload a new resume and begin practicing</p>
                <button onclick="window.location.href='/upload'" class="bg-blue-600 text-white px-6 py-2 rounded-lg hover:bg-blue-700 transition-colors duration-300">
                    Get Started
                </button>
            </div>
        `;
    }

    function generateStars(score) {
        const stars = Math.round(score / 2); // Convert 0-10 to 0-5 stars
        let starsHTML = '';
        for (let i = 1; i <= 5; i++) {
            if (i <= stars) {
                starsHTML += '<i class="fas fa-star"></i>';
            } else {
                starsHTML += '<i class="far fa-star"></i>';
            }
        }
        return starsHTML;
    }

    function getScoreColor(score) {
        if (score >= 8) return 'text-green-600';
        if (score >= 6) return 'text-yellow-600';
        return 'text-red-600';
    }
    </script>
</body>
</html>
"""

UPLOAD_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Upload Resume - AI Resume Interviewer</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');
        
        body {
            font-family: 'Inter', sans-serif;
            background: linear-gradient(135deg, #f8fafc 0%, #e2e8f0 100%);
            min-height: 100vh;
        }
        
        .gradient-bg {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        }
        
        .card-hover {
            transition: all 0.3s ease;
            box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1);
        }
        
        .card-hover:hover {
            transform: translateY(-5px);
            box-shadow: 0 20px 25px -5px rgba(0, 0, 0, 0.1), 0 10px 10px -5px rgba(0, 0, 0, 0.04);
        }
        
        .fade-in {
            animation: fadeIn 0.5s ease-in;
        }
        
        @keyframes fadeIn {
            from { opacity: 0; transform: translateY(20px); }
            to { opacity: 1; transform: translateY(0); }
        }
    </style>
</head>
<body class="antialiased">
    <!-- Navigation Header -->
    <header class="gradient-bg text-white">
        <div class="container mx-auto px-4 py-4">
            <div class="flex justify-between items-center">
                <div class="flex items-center space-x-4">
                    <a href="/dashboard" class="flex items-center space-x-2 hover:text-blue-200 transition-colors">
                        <i class="fas fa-arrow-left"></i>
                        <span>Back to Dashboard</span>
                    </a>
                </div>
                <div class="flex items-center space-x-4">
                    <span class="text-white/90">Welcome, <span id="nav-user-name">User</span></span>
                    <button id="nav-logout-btn" class="bg-white/20 text-white px-4 py-2 rounded-lg hover:bg-white/30 transition-colors duration-300">
                        <i class="fas fa-sign-out-alt mr-2"></i>Logout
                    </button>
                </div>
            </div>
        </div>
    </header>

    <!-- Main Content -->
    <main class="container mx-auto px-4 py-12 max-w-4xl">
        <!-- Upload Section -->
        <section class="mb-16 fade-in">
            <div class="bg-white rounded-2xl shadow-xl p-8 card-hover">
                <div class="flex flex-col items-center">
                    <div class="w-24 h-24 bg-blue-100 rounded-full flex items-center justify-center mb-6">
                        <i class="fas fa-file-pdf text-4xl text-blue-600"></i>
                    </div>
                    <h1 class="text-3xl font-bold text-gray-800 mb-4">Upload Your Resume</h1>
                    <p class="text-gray-600 text-center mb-6 text-lg">Upload your PDF resume to generate personalized interview questions</p>
                    
                    <!-- Job Targeting Section -->
                    <div class="w-full max-w-md mb-6">
                        <div class="grid grid-cols-2 gap-4">
                            <div>
                                <label for="job_role" class="block text-gray-700 text-sm font-medium mb-2">Target Job Role</label>
                                <select id="job_role" name="job_role" class="input-field w-full px-4 py-3 rounded-lg focus:outline-none border-2 border-gray-300">
                                    <option value="Software Engineer">Software Engineer</option>
                                    <option value="Data Scientist">Data Scientist</option>
                                    <option value="Frontend Developer">Frontend Developer</option>
                                    <option value="Backend Developer">Backend Developer</option>
                                    <option value="Full Stack Developer">Full Stack Developer</option>
                                    <option value="DevOps Engineer">DevOps Engineer</option>
                                    <option value="Machine Learning Engineer">ML Engineer</option>
                                    <option value="Product Manager">Product Manager</option>
                                    <option value="other">Other</option>
                                </select>
                            </div>
                            <div>
                                <label for="company_type" class="block text-gray-700 text-sm font-medium mb-2">Company Type</label>
                                <select id="company_type" name="company_type" class="input-field w-full px-4 py-3 rounded-lg focus:outline-none border-2 border-gray-300">
                                    <option value="tech">Tech Company</option>
                                    <option value="startup">Startup</option>
                                    <option value="enterprise">Large Enterprise</option>
                                    <option value="finance">Finance/Banking</option>
                                    <option value="consulting">Consulting</option>
                                </select>
                            </div>
                        </div>
                        <div id="custom_role_container" class="hidden mt-2">
                            <input type="text" id="custom_role" name="custom_role" 
                                   class="input-field w-full px-4 py-3 rounded-lg focus:outline-none border-2 border-gray-300" 
                                   placeholder="Enter specific job role">
                        </div>
                    </div>
                    
                    <div class="border-2 border-dashed border-gray-300 rounded-2xl p-8 w-full max-w-md text-center cursor-pointer hover:border-blue-400 transition-colors duration-300 mb-6" id="drop-zone">
                        <i class="fas fa-cloud-upload-alt text-4xl text-gray-400 mb-4"></i>
                        <p class="text-gray-500 mb-2">Drag & drop your PDF resume here</p>
                        <p class="text-sm text-gray-400 mb-4">or</p>
                        <button class="bg-blue-600 text-white px-6 py-2 rounded-lg hover:bg-blue-700 transition-colors duration-300" id="choose-file-btn">
                            Choose File
                        </button>
                        <input type="file" id="resume-upload" class="hidden" accept=".pdf">
                    </div>
                    
                    <div class="w-full max-w-md mb-6 hidden" id="file-info">
                        <div class="bg-gray-50 rounded-xl p-4 flex items-center justify-between">
                            <div class="flex items-center">
                                <i class="fas fa-file-pdf text-2xl text-red-500 mr-3"></i>
                                <div>
                                    <p class="font-medium text-gray-800" id="file-name">resume.pdf</p>
                                    <p class="text-sm text-gray-500" id="file-size">2.4 MB</p>
                                </div>
                            </div>
                            <button class="text-red-500 hover:text-red-700" id="remove-file">
                                <i class="fas fa-times"></i>
                            </button>
                        </div>
                    </div>
                    
                    <button id="analyze-btn" class="bg-gradient-to-r from-blue-600 to-purple-600 text-white px-8 py-3 rounded-xl font-medium hover:from-blue-700 hover:to-purple-700 transition-all duration-300 transform hover:scale-105 shadow-lg hidden">
                        <i class="fas fa-brain mr-2"></i> Analyze Resume & Generate Questions
                    </button>

                    <!-- AI Powered Notice -->
                    <div class="mt-4 text-center">
                        <div class="inline-flex items-center bg-green-50 text-green-700 px-4 py-2 rounded-full text-sm">
                            <i class="fas fa-robot mr-2"></i>
                            <span>Powered by AI - Advanced ATS analysis and question generation</span>
                        </div>
                    </div>

                    <!-- Resume Tips -->
                    <div class="mt-8 w-full max-w-md">
                        <div class="bg-blue-50 rounded-xl p-4">
                            <h3 class="font-semibold text-blue-800 mb-2">📝 Resume Tips:</h3>
                            <ul class="text-sm text-blue-700 space-y-1">
                                <li>• Ensure your resume is in PDF format</li>
                                <li>• Include sections like Experience, Education, Skills</li>
                                <li>• Use clear section headings</li>
                                <li>• Include specific projects and achievements</li>
                            </ul>
                        </div>
                    </div>
                </div>
            </div>
        </section>
    </main>

    <footer class="bg-gray-800 text-white py-8">
        <div class="container mx-auto px-4 text-center">
            <p>© 2025 AI Resume Interviewer. All rights reserved.</p>
        </div>
    </footer>

<script>
document.addEventListener('DOMContentLoaded', function() {
    // DOM Elements
    const dropZone = document.getElementById('drop-zone');
    const fileInput = document.getElementById('resume-upload');
    const fileInfo = document.getElementById('file-info');
    const fileName = document.getElementById('file-name');
    const fileSize = document.getElementById('file-size');
    const removeFileBtn = document.getElementById('remove-file');
    const analyzeBtn = document.getElementById('analyze-btn');
    const chooseFileBtn = document.getElementById('choose-file-btn');
    const navLogoutBtn = document.getElementById('nav-logout-btn');
    const navUserName = document.getElementById('nav-user-name');
    const jobRoleSelect = document.getElementById('job_role');
    const companyTypeSelect = document.getElementById('company_type');
    const customRoleContainer = document.getElementById('custom_role_container');
    const customRoleInput = document.getElementById('custom_role');

    // Load user info
    fetch('/get_user_info')
        .then(response => response.json())
        .then(data => {
            if (data.name) {
                navUserName.textContent = data.name;
            }
        });

    // Navigation logout
    navLogoutBtn.addEventListener('click', function() {
        fetch('/logout', { method: 'POST' })
            .then(() => {
                window.location.href = '/';
            });
    });

    // Job role selection handler
    jobRoleSelect.addEventListener('change', function() {
        if (this.value === 'other') {
            customRoleContainer.classList.remove('hidden');
        } else {
            customRoleContainer.classList.add('hidden');
        }
    });

    // File upload handling
    chooseFileBtn.addEventListener('click', () => fileInput.click());
    dropZone.addEventListener('click', () => fileInput.click());
    dropZone.addEventListener('dragover', (e) => { 
        e.preventDefault(); 
        dropZone.classList.add('border-blue-400', 'bg-blue-50');
    });
    dropZone.addEventListener('dragleave', () => { 
        dropZone.classList.remove('border-blue-400', 'bg-blue-50');
    });
    dropZone.addEventListener('drop', (e) => { 
        e.preventDefault(); 
        dropZone.classList.remove('border-blue-400', 'bg-blue-50'); 
        if (e.dataTransfer.files.length) handleFileUpload(e.dataTransfer.files[0]); 
    });

    fileInput.addEventListener('change', (e) => { 
        if (e.target.files.length) handleFileUpload(e.target.files[0]); 
    });
    
    removeFileBtn.addEventListener('click', (e) => { 
        e.stopPropagation(); 
        fileInput.value = ''; 
        fileInfo.classList.add('hidden'); 
        analyzeBtn.classList.add('hidden'); 
        uploadedFile = null; 
    });

    let uploadedFile = null;

    function handleFileUpload(file) {
        if (file.type !== 'application/pdf') {
            alert('Please upload a PDF resume.');
            return;
        }
        uploadedFile = file;
        fileName.textContent = file.name;
        fileSize.textContent = formatFileSize(file.size);
        fileInfo.classList.remove('hidden');
        analyzeBtn.classList.remove('hidden');
    }

    function formatFileSize(bytes) {
        if (bytes === 0) return '0 Bytes';
        const k = 1024;
        const sizes = ['Bytes', 'KB', 'MB', 'GB'];
        const i = Math.floor(Math.log(bytes) / Math.log(k));
        return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
    }

    analyzeBtn.addEventListener('click', async () => {
        if (!uploadedFile) return;
        
        analyzeBtn.disabled = true;
        analyzeBtn.innerHTML = '<i class="fas fa-spinner fa-spin mr-2"></i> Analyzing Resume with AI...';
        
        const formData = new FormData();
        formData.append('resume', uploadedFile);
        
        // Add job targeting information
        let jobRole = jobRoleSelect.value;
        if (jobRole === 'other' && customRoleInput.value.trim()) {
            jobRole = customRoleInput.value.trim();
        }
        formData.append('job_role', jobRole);
        formData.append('company_type', companyTypeSelect.value);

        try {
            const res = await fetch('/upload_resume', { method: 'POST', body: formData });
            const data = await res.json();

            if (data.error) {
                alert(data.error);
                return;
            }

            // Store questions and ATS data in session storage
            sessionStorage.setItem('interviewQuestions', JSON.stringify(data.questions));
            sessionStorage.setItem('resumeData', JSON.stringify({
                skills: data.skills,
                sections: data.sections
            }));
            sessionStorage.setItem('resumeAnalysis', JSON.stringify({
                ats_score: data.ats_score,
                ats_feedback: data.ats_feedback,
                improvement_suggestions: data.improvement_suggestions,
                category_scores: data.category_scores,
                skill_gaps: data.skill_gaps,
                resume_metrics: data.resume_metrics,
                ai_generated: data.ai_generated || false,
                ai_analysis: data.ai_analysis || false
            }));
            
            window.location.href = '/interview';
            
        } catch (error) {
            alert('Error analyzing resume. Please try again.');
        } finally {
            analyzeBtn.disabled = false;
            analyzeBtn.innerHTML = '<i class="fas fa-brain mr-2"></i> Analyze Resume & Generate Questions';
        }
    });
});
</script>
</body>
</html>
"""

INTERVIEW_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>AI Resume Interviewer - Practice Mock Interviews</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');
        
        body {
            font-family: 'Inter', sans-serif;
            background: linear-gradient(135deg, #f8fafc 0%, #e2e8f0 100%);
            min-height: 100vh;
        }
        
        .gradient-bg {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        }
        
        .card-hover {
            transition: all 0.3s ease;
            box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1);
        }
        
        .card-hover:hover {
            transform: translateY(-5px);
            box-shadow: 0 20px 25px -5px rgba(0, 0, 0, 0.1), 0 10px 10px -5px rgba(0, 0, 0, 0.04);
        }
        
        .voice-pulse {
            animation: pulse 2s infinite;
        }
        
        @keyframes pulse {
            0% {
                box-shadow: 0 0 0 0 rgba(79, 70, 229, 0.4);
            }
            70% {
                box-shadow: 0 0 0 20px rgba(79, 70, 229, 0);
            }
            100% {
                box-shadow: 0 0 0 0 rgba(79, 70, 229, 0);
            }
        }
        
        .progress-bar {
            transition: width 0.3s ease;
        }
        
        .fade-in {
            animation: fadeIn 0.5s ease-in;
        }
        
        @keyframes fadeIn {
            from { opacity: 0; transform: translateY(20px); }
            to { opacity: 1; transform: translateY(0); }
        }

        /* Conversation box */
        #conversation {
          max-height: 360px;
          overflow-y: auto;
          padding: 12px;
          border-radius: 12px;
          background: linear-gradient(180deg, rgba(255,255,255,0.95), rgba(255,255,255,0.9));
        }
        .msg-interviewer { color: #0f172a; font-weight: 600; margin: 8px 0; }
        .msg-user { color: #064e3b; margin: 6px 0 6px 12px; }
        .msg-feedback { color: #7c3aed; font-style: italic; margin-left: 8px; }
    </style>
</head>
<body class="antialiased">
    <!-- Navigation Header -->
    <header class="gradient-bg text-white">
        <div class="container mx-auto px-4 py-4">
            <div class="flex justify-between items-center">
                <div class="flex items-center space-x-4">
                    <a href="/dashboard" class="flex items-center space-x-2 hover:text-blue-200 transition-colors">
                        <i class="fas fa-arrow-left"></i>
                        <span>Back to Dashboard</span>
                    </a>
                </div>
                <div class="flex items-center space-x-4">
                    <span class="text-white/90">Welcome, <span id="nav-user-name">User</span></span>
                    <button id="nav-logout-btn" class="bg-white/20 text-white px-4 py-2 rounded-lg hover:bg-white/30 transition-colors duration-300">
                        <i class="fas fa-sign-out-alt mr-2"></i>Logout
                    </button>
                </div>
            </div>
        </div>
    </header>

    <!-- Main Content -->
    <main class="container mx-auto px-4 py-12 max-w-6xl">
        <!-- Interview Section -->
        <section id="interview-section" class="mb-16 fade-in">
            <div class="bg-white rounded-2xl shadow-xl p-8">
                <div class="flex items-start gap-8">
                    <div class="w-2/3">
                        <h2 class="text-2xl font-bold mb-4">Voice Interview Session</h2>

                        <!-- AI Powered Notice -->
                        <div id="ai-notice" class="mb-4 p-3 bg-green-50 rounded-lg border border-green-200 hidden">
                            <div class="flex items-center">
                                <i class="fas fa-robot text-green-600 mr-2"></i>
                                <span class="text-green-700 text-sm font-medium">AI-Generated Questions: Tailored to your resume</span>
                            </div>
                        </div>

                        <!-- Listening indicator -->
                        <p id="status-indicator" class="hidden text-blue-600 font-semibold mb-2">🎤 Listening...</p>

                        <div id="conversation" aria-live="polite"></div>

                        <div class="mt-6 flex gap-3">
                            <button id="start-interview-btn" class="bg-green-600 text-white px-6 py-2 rounded-lg">Start Interview</button>
                            <button id="stop-interview-btn" class="bg-red-600 text-white px-6 py-2 rounded-lg hidden">Stop</button>
                        </div>
                    </div>

                    <div class="w-1/3">
                        <h3 class="text-xl font-semibold mb-4">Controls & Stats</h3>
                        <div class="bg-gray-50 rounded-xl p-4 mb-4">
                            <p><strong>Question:</strong> <span id="q-count">0</span> / <span id="q-total">0</span></p>
                            <p class="mt-2"><strong>Current:</strong> <span id="current-short">-</span></p>
                        </div>

                        <div class="bg-gray-50 rounded-xl p-4">
                            <h4 class="font-medium mb-2">Voice</h4>
                            <p class="text-sm text-gray-600 mb-3">Using browser TTS + STT (Chrome recommended).</p>
                            <button id="replay-btn" class="bg-blue-600 text-white px-4 py-2 rounded-lg hidden"><i class="fas fa-play mr-2"></i> Replay</button>
                        </div>
                    </div>
                </div>
            </div>
        </section>

        <!-- Results Section -->
        <section id="results-section" class="mb-16 hidden fade-in">
            <div class="bg-white rounded-2xl shadow-xl p-8">
                <h2 class="text-2xl font-bold mb-4">Interview Results & Feedback</h2>
                <div id="results-content"></div>
                <div class="mt-6 flex gap-3">
                    <button id="download-report" class="bg-blue-600 text-white px-6 py-2 rounded-lg">Download Report</button>
                    <button id="restart-btn" class="bg-gray-600 text-white px-6 py-2 rounded-lg">Try Another Interview</button>
                    <a href="/dashboard" class="bg-purple-600 text-white px-6 py-2 rounded-lg hover:bg-purple-700 transition-colors duration-300 inline-flex items-center">
                        <i class="fas fa-tachometer-alt mr-2"></i> Dashboard
                    </a>
                </div>
            </div>
        </section>
    </main>

    <footer class="bg-gray-800 text-white py-8">
        <div class="container mx-auto px-4 text-center">
            <p>© 2025 AI Resume Interviewer. All rights reserved.</p>
        </div>
    </footer>

<script>
document.addEventListener('DOMContentLoaded', function() {
    // DOM Elements
    const interviewSection = document.getElementById('interview-section');
    const resultsSection = document.getElementById('results-section');
    const startInterviewBtn = document.getElementById('start-interview-btn');
    const stopInterviewBtn = document.getElementById('stop-interview-btn');
    const conversation = document.getElementById('conversation');
    const qCountEl = document.getElementById('q-count');
    const qTotalEl = document.getElementById('q-total');
    const currentShort = document.getElementById('current-short');
    const resultsContent = document.getElementById('results-content');
    const downloadReport = document.getElementById('download-report');
    const restartBtn = document.getElementById('restart-btn');
    const navLogoutBtn = document.getElementById('nav-logout-btn');
    const navUserName = document.getElementById('nav-user-name');
    const aiNotice = document.getElementById('ai-notice');

    // State
    let questions = JSON.parse(sessionStorage.getItem('interviewQuestions') || '[]');
    let currentIndex = 0;
    let answersLog = []; // store {question, answer, feedback, score}

    // Load user info
    fetch('/get_user_info')
        .then(response => response.json())
        .then(data => {
            if (data.name) {
                navUserName.textContent = data.name;
            }
        });

    // Check if questions are AI-generated
    const resumeAnalysis = JSON.parse(sessionStorage.getItem('resumeAnalysis') || '{}');
    if (resumeAnalysis.ai_generated) {
        aiNotice.classList.remove('hidden');
    }

    // Navigation logout
    navLogoutBtn.addEventListener('click', function() {
        fetch('/logout', { method: 'POST' })
            .then(() => {
                window.location.href = '/';
            });
    });

    // Initialize questions
    qTotalEl.textContent = questions.length;

    startInterviewBtn.addEventListener('click', () => {
        startInterviewBtn.classList.add('hidden');
        stopInterviewBtn.classList.remove('hidden');
        currentIndex = 0;
        answersLog = [];
        askNextQuestion();
    });

    stopInterviewBtn.addEventListener('click', () => {
        stopInterviewBtn.classList.add('hidden');
        startInterviewBtn.classList.remove('hidden');
        finishInterview();
    });

    restartBtn.addEventListener('click', () => {
        // Reset to upload section
        window.location.href = '/upload';
    });

    downloadReport.addEventListener('click', () => {
        const blob = new Blob([JSON.stringify(answersLog, null, 2)], {type: 'application/json'});
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = 'interview_report.json';
        a.click();
        URL.revokeObjectURL(url);
    });

    function addConversation(role, text, cls) {
        const p = document.createElement('div');
        p.className = cls;
        p.textContent = role + ': ' + text;
        conversation.appendChild(p);
        conversation.scrollTop = conversation.scrollHeight;
    }

    // Two-person flow
    function askNextQuestion() {
        if (currentIndex >= questions.length) {
            finishInterview();
            return;
        }
        const q = questions[currentIndex];
        qCountEl.textContent = currentIndex + 1;
        currentShort.textContent = q.length > 40 ? q.slice(0,40) + '...' : q;
        addConversation('Interviewer', q, 'msg-interviewer');
        speakText(q, () => {
            // start listening immediately
            listenOnce(async (answer) => {
                addConversation('You', answer, 'msg-user');

                // send to backend for evaluation
                const resp = await fetch('/evaluate_answer', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({ question: q, answer: answer })
                });
                const evalData = await resp.json();
                addConversation('Interviewer', evalData.feedback, 'msg-feedback');

                // store in log
                answersLog.push({
                    question: q,
                    answer: answer,
                    feedback: evalData.feedback,
                    score: evalData.score ?? null
                });

                // speak feedback then next
                speakText(evalData.feedback, () => {
                    currentIndex++;
                    setTimeout(askNextQuestion, 400); // small pause
                });
            });
        });
    }

    function finishInterview() {
        addConversation('Interviewer', 'Thank you — interview finished. Showing results...', 'msg-interviewer');
        interviewSection.classList.add('hidden');
        resultsSection.classList.remove('hidden');

        // Calculate overall score
        const totalScore = answersLog.reduce((sum, item) => sum + (item.score || 0), 0);
        const averageScore = answersLog.length > 0 ? (totalScore / answersLog.length * 10).toFixed(1) : 0;

        // Save session to database
        saveInterviewSession(averageScore);

        // Get ATS analysis from session storage
        const atsData = JSON.parse(sessionStorage.getItem('resumeAnalysis') || '{}');

        // populate results content
        resultsContent.innerHTML = '';
        
        // Overall feedback with ATS score
        const overallFeedback = document.createElement('div');
        overallFeedback.className = 'mb-6 p-4 bg-blue-50 rounded-lg';
        overallFeedback.innerHTML = `
            <h3 class="text-xl font-bold mb-2">Overall Performance: ${averageScore}/10</h3>
            <p class="mb-2">${getOverallFeedback(averageScore)}</p>
            ${atsData.ats_score ? `
                <div class="mt-3 p-3 bg-white rounded border">
                    <h4 class="font-semibold mb-1">Resume ATS Score: ${atsData.ats_score}/100</h4>
                    <p class="text-sm text-gray-600">${getATSFeedback(atsData.ats_score)}</p>
                </div>
            ` : ''}
            ${atsData.ai_generated ? `
                <div class="mt-2 p-2 bg-green-50 rounded border border-green-200">
                    <p class="text-sm text-green-700"><i class="fas fa-robot mr-1"></i> Questions were AI-generated based on your resume</p>
                </div>
            ` : ''}
            ${atsData.ai_analysis ? `
                <div class="mt-2 p-2 bg-blue-50 rounded border border-blue-200">
                    <p class="text-sm text-blue-700"><i class="fas fa-brain mr-1"></i> ATS analysis powered by advanced AI techniques</p>
                </div>
            ` : ''}
        `;
        resultsContent.appendChild(overallFeedback);

        // ATS Improvement Suggestions
        if (atsData.improvement_suggestions && atsData.improvement_suggestions.length > 0) {
            const atsSuggestions = document.createElement('div');
            atsSuggestions.className = 'mb-6 p-4 bg-yellow-50 rounded-lg';
            atsSuggestions.innerHTML = `
                <h3 class="text-xl font-bold mb-2">📝 Resume Improvement Suggestions</h3>
                <div class="space-y-2">
                    ${atsData.improvement_suggestions.map(suggestion => `
                        <div class="p-2 bg-white rounded text-sm">${suggestion}</div>
                    `).join('')}
                </div>
            `;
            resultsContent.appendChild(atsSuggestions);
        }

        // Detailed results
        let good = 0;
        answersLog.forEach((it, idx) => {
            const el = document.createElement('div');
            el.className = 'mb-4 p-4 border rounded-lg bg-white';
            el.innerHTML = `
                <div class="flex justify-between items-start mb-2">
                    <strong class="text-lg">Q${idx+1}:</strong>
                    <span class="text-sm font-medium ${getScoreColor(it.score * 10)}">${(it.score * 10).toFixed(1)}/10</span>
                </div>
                <p class="mb-2"><strong>Question:</strong> ${htmlEscape(it.question)}</p>
                <p class="mb-2"><strong>Your answer:</strong> ${htmlEscape(it.answer)}</p>
                <div class="mt-2 p-3 bg-gray-50 rounded">
                    <strong>Feedback:</strong> ${htmlEscape(it.feedback).replace(/\\n/g, '<br>')}
                </div>
            `;
            resultsContent.appendChild(el);
            if (it.score && it.score >= 0.7) good++;
        });

        const summary = document.createElement('div');
        summary.className = 'mb-4 p-4 bg-green-50 rounded-lg';
        summary.innerHTML = `<strong>Summary:</strong> ${good} of ${answersLog.length} answers are strong.`;
        resultsContent.appendChild(summary);
    }

    function getOverallFeedback(score) {
        if (score >= 9) return "Outstanding performance! You demonstrated excellent communication skills and technical knowledge.";
        if (score >= 8) return "Excellent work! Your answers were well-structured and demonstrated strong expertise.";
        if (score >= 7) return "Good performance! With some refinement, you'll be interview-ready.";
        if (score >= 6) return "Solid foundation. Focus on providing more specific examples and structuring your answers.";
        return "Keep practicing! Focus on answering the question directly and providing concrete examples.";
    }

    function getATSFeedback(score) {
        if (score >= 85) return "Excellent ATS compatibility! Your resume should perform very well with applicant tracking systems.";
        if (score >= 70) return "Good ATS compatibility. Minor optimizations could further improve your results.";
        if (score >= 50) return "Moderate ATS compatibility. Several areas need improvement for better results.";
        return "Poor ATS compatibility. Significant improvements needed to pass ATS screening.";
    }

    function getScoreColor(score) {
        if (score >= 8) return 'text-green-600';
        if (score >= 6) return 'text-yellow-600';
        return 'text-red-600';
    }

    function saveInterviewSession(overallScore) {
        const sessionData = {
            title: 'Resume-based Mock Interview',
            questions_count: answersLog.length,
            overall_score: parseFloat(overallScore),
            qa_pairs: answersLog,
            status: 'completed',
            feedback: getOverallFeedback(overallScore),
            timestamp: new Date().toISOString()
        };

        fetch('/save_interview_session', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(sessionData)
        });
    }

    // TTS helper
    function speakText(text, onend) {
        const u = new SpeechSynthesisUtterance(text);
        u.lang = 'en-US';
        u.rate = 1.0;
        u.onend = onend;
        window.speechSynthesis.speak(u);
    }

    // STT: listen once and return recognized text
    function listenOnce(callback) {
        // Show a "Listening..." message to the user
        document.getElementById('status-indicator')?.classList.remove('hidden');

        // Initialize SpeechRecognition (browser dependent)
        const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
        if (!SpeechRecognition) {
            alert("SpeechRecognition not supported in this browser. Use Chrome.");
            callback('');
            return;
        }

        const recognition = new SpeechRecognition();
        recognition.lang = "en-US";
        recognition.interimResults = false;
        recognition.maxAlternatives = 1;

        recognition.start();

        recognition.onresult = (event) => {
            // Hide the message when an answer is received
            document.getElementById('status-indicator')?.classList.add('hidden');
            
            const transcript = event.results[0][0].transcript;
            console.log("🎤 User said:", transcript);
            recognition.stop();
            callback(transcript);
        };

        recognition.onerror = (ev) => {
            document.getElementById('status-indicator')?.classList.add('hidden');
            console.error("❌ Speech recognition error:", ev.error);
            recognition.stop();
            addConversation('System', 'Could not understand — please try again.', 'msg-feedback');
            callback('');
        };
    }

    // small helper to escape html in results display
    function htmlEscape(str) {
        if (!str) return '';
        return str.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
    }

});
</script>
</body>
</html>
"""

# ---------------------- ROUTES ----------------------

@app.route('/')
def index():
    if 'user_email' in session:
        return redirect(url_for('dashboard'))
    return render_template_string(LOGIN_HTML)

@app.route('/login', methods=['POST'])
def login():
    data = request.json or {}
    email = data.get('email', '').lower()
    password = data.get('password', '')
    
    user_data = get_user_data(email)
    if user_data and user_data.get('password') == password:
        session['user_email'] = email
        session['user_name'] = user_data.get('name', 'User')
        return jsonify({"success": True, "message": "Login successful"})
    elif email == 'demo@example.com' and password == 'password123':
        # Create demo user if not exists
        demo_user = {
            'email': 'demo@example.com',
            'password': 'password123',
            'name': 'Demo User',
            'created_at': datetime.now().isoformat(),
            'sessions': []
        }
        save_user_data('demo@example.com', demo_user)
        session['user_email'] = 'demo@example.com'
        session['user_name'] = 'Demo User'
        return jsonify({"success": True, "message": "Login successful"})
    else:
        return jsonify({"success": False, "message": "Invalid email or password"}), 401

@app.route('/signup', methods=['POST'])
def signup():
    data = request.json or {}
    email = data.get('email', '').lower()
    password = data.get('password', '')
    name = data.get('name', '')
    
    if not email or not password or not name:
        return jsonify({"success": False, "message": "All fields are required"}), 400
    
    if get_user_data(email):
        return jsonify({"success": False, "message": "Email already registered"}), 400
    
    user_data = {
        'email': email,
        'password': password,
        'name': name,
        'created_at': datetime.now().isoformat(),
        'sessions': []
    }
    
    if save_user_data(email, user_data):
        session['user_email'] = email
        session['user_name'] = name
        return jsonify({"success": True, "message": "Account created successfully"})
    else:
        return jsonify({"success": False, "message": "Error creating account"}), 500

@app.route('/logout', methods=['POST'])
def logout():
    session.clear()
    return jsonify({"success": True})

@app.route('/dashboard')
@login_required
def dashboard():
    return render_template_string(DASHBOARD_HTML)

@app.route('/upload')
@login_required
def upload():
    return render_template_string(UPLOAD_HTML)

@app.route('/interview')
@login_required
def interview():
    return render_template_string(INTERVIEW_HTML)

@app.route('/get_user_info')
@login_required
def get_user_info():
    return jsonify({
        'email': session.get('user_email'),
        'name': session.get('user_name')
    })

@app.route('/get_user_progress')
@login_required
def get_user_progress():
    email = session.get('user_email')
    sessions = get_user_sessions(email, limit=10)
    
    progress = calculate_user_progress(sessions)
    
    total_sessions = len(sessions)
    if sessions:
        avg_score = sum(session.get('overall_score', 0) for session in sessions) / total_sessions
        if total_sessions >= 2:
            improvement = max(0, (sessions[0].get('overall_score', 0) - sessions[1].get('overall_score', 0)) * 10)
        else:
            improvement = 0
    else:
        avg_score = 0
        improvement = 0
    
    # Get ATS score from recent resume analysis
    ats_data = session.get('resume_analysis', {})
    ats_score = ats_data.get('ats_score', 0)
    
    stats = {
        'average_score': avg_score,
        'total_sessions': total_sessions,
        'improvement': improvement,
        'ats_score': ats_score,
        'skills_mastered': progress.get('technical', 0) // 25,
        'confidence_level': min(4, progress.get('confidence', 0) // 25)
    }
    
    return jsonify({
        'success': True,
        'progress': progress,
        'stats': stats,
        'recent_sessions': sessions[:5],
        'resume_analysis': ats_data
    })

@app.route('/upload_resume', methods=['POST'])
@login_required
def upload_resume():
    try:
        if 'resume' not in request.files:
            return jsonify({"error": "No file uploaded. Please attach a PDF resume in the upload box."}), 400
        
        file = request.files['resume']
        if file.filename == '':
            return jsonify({"error": "Empty filename."}), 400
        
        if not file.filename.lower().endswith('.pdf'):
            return jsonify({"error": "Only PDF resumes are supported. Please upload a PDF file."}), 400

        print(f"📄 Processing file: {file.filename}")
        
        # Extract text from PDF
        text = extract_text_from_pdf_file(file)
        print(f"📝 Extracted text length: {len(text)} characters")
        
        if not text or len(text.strip()) < 50:
            return jsonify({"error": "Could not extract text from PDF. Please ensure it's a text-based PDF (not a scanned image)."}), 400

        if not looks_like_resume(text):
            return jsonify({"error": "Uploaded document doesn't look like a resume. Please upload a proper resume with sections like Education, Experience, Skills."}), 400

        # Get job targeting information
        job_role = request.form.get('job_role', 'Software Engineer')
        company_type = request.form.get('company_type', 'tech')
        
        print(f"🎯 Analyzing for role: {job_role}")
        
        # Use simplified resume analysis
        analysis = analyze_resume_basic(text, job_role)
        print(f"✅ Basic analysis completed. ATS Score: {analysis['ats_score']}")
        
        # Extract skills for question generation
        skills = analysis['keyword_analysis']['skills']
        print(f"🔧 Skills identified: {len(skills)}")
        
        # Generate questions using simple method
        try:
            resume_data = extract_basic_resume_data(text)
            questions = generate_ai_questions_simple(resume_data, skills, job_role)
            ai_generated = False  # Using simple method, not AI
            print(f"✅ Successfully generated {len(questions)} questions")
        except Exception as e:
            print(f"❌ Question generation failed: {e}")
            # Fallback to basic questions
            questions = [
                "Can you walk me through your resume?",
                "What are your strongest technical skills?",
                "Tell me about a challenging project you worked on.",
                "How do you approach problem-solving?",
                "What are your career goals?",
                "Why are you interested in this role?",
                "How do you handle tight deadlines?",
                "Describe your experience working in a team.",
                "What new technologies have you learned recently?",
                "Where do you see yourself in 5 years?"
            ]
            ai_generated = False
        
        questions = [q.strip() for q in questions if isinstance(q, str) and len(q.strip()) > 5]
        questions = questions[:12]

        # Store analysis in session for later display
        session['resume_analysis'] = {
            'ats_score': analysis['ats_score'],
            'category_scores': analysis['category_scores'],
            'keyword_analysis': analysis['keyword_analysis'],
            'detailed_feedback': analysis['detailed_feedback'],
            'improvement_recommendations': analysis['improvement_recommendations'],
            'skills_count': len(skills),
            'experience_count': len(resume_data['experience']),
            'projects_count': len(resume_data['projects']),
            'education_count': len(resume_data['education']),
            'ai_generated': ai_generated,
            'ai_analysis': False  # Using basic analysis
        }

        return jsonify({
            "message": "Resume analyzed successfully",
            "sections": list(resume_data['sections'].keys()),
            "skills": skills,
            "questions": questions,
            "ats_score": analysis['ats_score'],
            "ats_feedback": analysis['detailed_feedback'],
            "improvement_suggestions": analysis['improvement_recommendations'],
            "category_scores": analysis['category_scores'],
            "skill_gaps": analysis['skill_gap_analysis'],
            "resume_metrics": {
                "skills_count": len(skills),
                "experience_count": len(resume_data['experience']),
                "projects_count": len(resume_data['projects']),
                "education_count": len(resume_data['education'])
            },
            "ai_generated": ai_generated,
            "ai_analysis": False
        })

    except Exception as e:
        print(f"❌ Error in upload_resume: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": f"Server error during resume analysis: {str(e)}"}), 500

@app.route('/evaluate_answer', methods=['POST'])
@login_required
def evaluate_answer():
    data = request.json or {}
    question = data.get('question', '')
    answer = data.get('answer', '')
    feedback, score = evaluate_answer_contextual(question, answer)
    return jsonify({"feedback": feedback, "score": score})

@app.route('/save_interview_session', methods=['POST'])
@login_required
def save_interview_session():
    data = request.json or {}
    email = session.get('user_email')
    
    session_data = {
        'timestamp': datetime.now().isoformat(),
        'title': data.get('title', 'Mock Interview'),
        'questions_count': data.get('questions_count', 0),
        'overall_score': data.get('overall_score', 0),
        'qa_pairs': data.get('qa_pairs', []),
        'status': 'completed',
        'feedback': data.get('feedback', '')
    }
    
    session_id = save_user_interview_session(email, session_data)
    if session_id:
        return jsonify({"success": True, "session_id": session_id})
    else:
        return jsonify({"success": False, "message": "Failed to save session"}), 500

if __name__ == '__main__':
    app.run(debug=True)