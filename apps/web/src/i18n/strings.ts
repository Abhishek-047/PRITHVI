export type Locale = "en" | "hi" | "ta";

export interface AppStrings {
  appTitle: string;
  analyseArea: string;
  layers: string;
  timeScrubber: string;
  scenario: string;
  validation: string;
  safepath: string;
  fogMode: string;
  sourceHealth: string;
  alerts: string;
  impact: string;
  methods: string;
  briefing: string;
  guidedTour: string;
  peopleExposed: string;
  buildingsExposed: string;
  floodedArea: string;
  floodedPixels: string;
  tourStep1: string;
  tourStep2: string;
  tourStep3: string;
  tourNext: string;
}

export const STRINGS: Record<Locale, AppStrings> = {
  en: {
    appTitle: "PRITHVI",
    analyseArea: "Analyse this area",
    layers: "Layers & Provenance",
    timeScrubber: "Forecast Horizon",
    scenario: "Scenario",
    validation: "Validation",
    safepath: "SafePath",
    fogMode: "Fog Mode",
    sourceHealth: "Sources",
    alerts: "Alerts",
    impact: "Impact",
    methods: "Methods & Limits",
    briefing: "Briefing",
    guidedTour: "Guided Tour",
    peopleExposed: "People exposed",
    buildingsExposed: "Buildings exposed",
    floodedArea: "Flooded area",
    floodedPixels: "Flooded pixels",
    tourStep1: "Welcome to PRITHVI — Assam 2022 flood region selected",
    tourStep2: "Toggle the flood layer to view observed inundation",
    tourStep3: "Open SafePath and pick origin/destination for lower-risk routing",
    tourNext: "Next step",
  },
  hi: {
    appTitle: "पृथ्वी",
    analyseArea: "इस क्षेत्र का विश्लेषण करें",
    layers: "परतें और स्रोत",
    timeScrubber: "पूर्वानुमान समय",
    scenario: "परिदृश्य",
    validation: "सत्यापन",
    safepath: "सेफपाथ",
    fogMode: "फॉग मोड",
    sourceHealth: "स्रोत",
    alerts: "चेतावनियाँ",
    impact: "प्रभाव",
    methods: "विधियाँ और सीमाएँ",
    briefing: "सारांश",
    guidedTour: "मार्गदर्शित टूर",
    peopleExposed: "बाढ़ प्रभावित लोग",
    buildingsExposed: "प्रभावित भवन",
    floodedArea: "बाढ़ प्रभावित क्षेत्र",
    floodedPixels: "बाढ़ प्रभावित पिक्सेल",
    tourStep1: "PRITHVI में आपका स्वागत है — असम 2022 बाढ़ क्षेत्र चयनित",
    tourStep2: "बाढ़ परत को टॉगल करके देखें अवलोकन जलमग्न क्षेत्र",
    tourStep3: "SafePath खोलें और मूल/गंतव्य चुनें कम जोखिम मार्ग के लिए",
    tourNext: "अगला चरण",
  },
  ta: {
    appTitle: "பிருத்வி",
    analyseArea: "இந்த பகுதியை பகுப்பாய்வு செய்",
    layers: "அடுக்குகள் & ஆதாரம்",
    timeScrubber: "முன்னறிவிப்பு நேரம்",
    scenario: "காட்சி",
    validation: "சரிபார்ப்பு",
    safepath: "பாதுகாப்பு பாதை",
    fogMode: "பனி நிலை",
    sourceHealth: "ஆதாரங்கள்",
    alerts: "எச்சரிக்கைகள்",
    impact: "தாக்கம்",
    methods: "முறைகள் & வரம்புகள்",
    briefing: "சுருக்கம்",
    guidedTour: "வழிகாட்டுதல்",
    peopleExposed: "பலி அடைந்த மக்கள்",
    buildingsExposed: "பலி அடைந்த கட்டிடங்கள்",
    floodedArea: "பலி அடைந்த பகுதி",
    floodedPixels: "பலி அடைந்த பிக்சல்கள்",
    tourStep1: "PRITHVI-க்கு வரவேற்பு — அசாம் 2022 வெள்ளப் பகுதி தேர்ந்தெடுக்கப்பட்டது",
    tourStep2: "வெள்ள அடுக்கை மாற�ிட்டு காண்க கணmıştha பகுதி",
    tourStep3: "SafePath திறந்து துவக்கம்/இடைமுகத்தை தேர்ந்தெடுங்கள் குறைந்த அபாய வழிக்கு",
    tourNext: "அடுத்து",
  },
};
