import type { IconName } from "./components/Icon";

export interface Topic {
  id: string;
  label: string;
  icon: IconName;
  /** Sent to the counselling agent as the user's message. */
  prompt: string;
}

/** Career-counselling entry points. Each one starts a real conversation with the agent. */
export const TOPICS: Topic[] = [
  {
    id: "discovery",
    label: "Career discovery",
    icon: "compass",
    prompt: "Help me discover which career suits my interests, academic strengths, and personality.",
  },
  {
    id: "education",
    label: "Educational guidance",
    icon: "graduation",
    prompt: "I need guidance on my next educational step. What options do I have after my current level of education?",
  },
  {
    id: "degree",
    label: "Degree selection",
    icon: "layers",
    prompt: "Help me choose the right degree. Compare the main options by subjects, difficulty, and job prospects.",
  },
  {
    id: "recommendations",
    label: "Career recommendations",
    icon: "star",
    prompt: "Recommend realistic career options for me and explain the skills each one requires.",
  },
  {
    id: "roadmap",
    label: "Learning roadmap",
    icon: "map",
    prompt: "Build me a personalised step-by-step learning roadmap for the career I want to pursue.",
  },
  {
    id: "skills",
    label: "Skills assessment",
    icon: "assess",
    prompt: "Help me assess my current skills and identify the gaps I need to close for my target career.",
  },
  {
    id: "admission",
    label: "Admission guidance",
    icon: "campus",
    prompt: "Are admissions for UoT Nowshera currently open, and which programs, eligibility criteria, and deadlines should I know about?",
  },
  {
    id: "internships",
    label: "Internships & growth",
    icon: "briefcase",
    prompt: "How can I find internships and build my professional profile, CV, and interview skills?",
  },
];

export interface Suggestion {
  icon: IconName;
  text: string;
}

export const SUGGESTIONS: Suggestion[] = [
  {
    icon: "graduation",
    text: "I recently completed Intermediate (FSc/ICS/FA) and need help choosing a degree and career path.",
  },
  {
    icon: "layers",
    text: "Compare AI, Software Engineering, and Cybersecurity for a university student.",
  },
  {
    icon: "map",
    text: "Build a step-by-step roadmap to become a Data Scientist or Machine Learning Engineer.",
  },
  {
    icon: "briefcase",
    text: "I'm graduating soon. How can I strengthen my CV and prepare for internships?",
  },
];

/** Real guidance areas: each one starts a conversation with the assistant. No listings are invented here. */
export interface GuidanceArea {
  id: string;
  title: string;
  summary: string;
  icon: IconName;
  prompt: string;
}

export const OPPORTUNITY_AREAS: GuidanceArea[] = [
  {
    id: "admission",
    title: "Admissions",
    summary: "Programs, eligibility, and the dates to confirm with the university.",
    icon: "campus",
    prompt: "Which programs does UoT Nowshera offer, and what are the eligibility criteria and how do I apply?",
  },
  {
    id: "internships",
    title: "Internships",
    summary: "Build your CV, profile, and interview skills for internships.",
    icon: "briefcase",
    prompt: "How can I find internships and build my professional profile, CV, and interview skills?",
  },
  {
    id: "scholarships",
    title: "Scholarships and fees",
    summary: "Financial support and what the university has published about fees.",
    icon: "star",
    prompt: "Which scholarships and financial aid does UoT Nowshera offer, and what are the fee details?",
  },
  {
    id: "degrees",
    title: "Degree choice",
    summary: "Compare degrees by subjects, difficulty, and career prospects.",
    icon: "layers",
    prompt: "Help me choose the right degree. Compare the main options by subjects, difficulty, and job prospects.",
  },
  {
    id: "roadmap",
    title: "Learning roadmap",
    summary: "A step-by-step plan for the career you want.",
    icon: "map",
    prompt: "Build me a personalised step-by-step learning roadmap for the career I want to pursue.",
  },
];

/** Official university pages the assistant draws from, with a question to ask about each. */
export const OFFICIAL_SOURCES: GuidanceArea[] = [
  {
    id: "phd",
    title: "PhD admission policy",
    summary: "Official eligibility, CGPA, and admission-test rules.",
    icon: "book",
    prompt: "What are the eligibility criteria for PhD admission at UoT Nowshera?",
  },
  {
    id: "calendar",
    title: "Academic calendar",
    summary: "Semester dates published by the university.",
    icon: "calendar",
    prompt: "What important academic calendar dates has UoT Nowshera published for this year?",
  },
  {
    id: "degrees-official",
    title: "Degree programs",
    summary: "Undergraduate and graduate programs offered.",
    icon: "graduation",
    prompt: "Which undergraduate and graduate degree programs does UoT Nowshera offer?",
  },
];

export interface SourceInfo {
  title: string;
  /** Shown with the gold "Verified" badge only when the source record itself is marked verified. */
  verified: boolean;
}

/** Friendly names for knowledge-base files the assistant cites. Unknown files fall back to a tidied name. */
const SOURCE_LABELS: Record<string, SourceInfo> = {
  "19_PhD_Eligibility_Policy_Official.md": {
    title: "PhD Admission & Eligibility Policy (official)",
    verified: true,
  },
  "18_PhD_Admission_Requirements.md": { title: "PhD admission requirements summary", verified: false },
  "admission_cycles.json": { title: "Admission cycles and deadlines", verified: false },
  "02_Admission_Information.md": { title: "Admission information", verified: false },
  "05_Eligibility_Criteria.md": { title: "Eligibility criteria", verified: false },
  "06_Fee_Structure.md": { title: "Fee structure", verified: false },
  "15_Official_Notifications.md": { title: "Official notifications", verified: false },
  "17_Faculty_and_HODs.md": { title: "Faculty and heads of department", verified: false },
  "general_career_guide.md": { title: "General career guide", verified: false },
};

/** Turns a knowledge-base file name into a readable source label. */
export function describeSource(path: string): SourceInfo {
  // The API returns paths such as "University-Knowledge-Base/19_....md"; only the file name matters here.
  const file = path.split(/[\/]/).pop() ?? path;
  const known = SOURCE_LABELS[file];
  if (known) return known;
  const title = file
    .replace(/\.[a-z]+$/i, "")
    .replace(/^\d+[_-]?/, "")
    .replace(/[_-]+/g, " ")
    .trim();
  return { title: title ? title.charAt(0).toUpperCase() + title.slice(1) : "Official source", verified: false };
}
