import {createBrowserRouter,Navigate} from "react-router-dom";
import {AppShell} from "./AppShell";
import {NetworkLibrary} from "./pages/NetworkWorkspace";
import {MixedReview} from "./pages/MixedReview";
import {CloudHome,CurrentHome,CurrentStudy,CurrentPractice,CurrentLibrary,CurrentMore,CurrentNotebook} from "./pages/CloudWorkspace";
import {NetworkCourse} from "./pages/NetworkCourse";
import {KnowledgeCheck} from "./pages/KnowledgeCheck";
import {CompanionPage} from "./pages/CompanionPage";
import {JourneyPage} from "./pages/JourneyPage";

export const router=createBrowserRouter([{path:"/",element:<AppShell/>,children:[
 {index:true,element:<CurrentHome/>},
 {path:"cloud-practitioner",element:<CloudHome/>},
 {path:"network-plus/library",element:<NetworkLibrary/>},
 {path:"network-plus/practice",element:<MixedReview title="Network+ practice" fixedCertification="N10-009"/>},
 {path:"network-plus",element:<NetworkCourse/>},
 {path:"network-plus/:unitId",element:<NetworkCourse/>},
 {path:"study",element:<CurrentStudy/>},
 {path:"study/*",element:<Navigate to="/mastery" replace/>},
 {path:"mastery",element:<CurrentPractice/>},
 {path:"mastery/*",element:<Navigate to="/mastery" replace/>},
 {path:"lessons",element:<CurrentNotebook/>},
 {path:"lessons/review",element:<CurrentPractice/>},
 {path:"lessons/:lessonId/check",element:<KnowledgeCheck/>},
 {path:"lessons/:lessonId",element:<CurrentNotebook/>},
 {path:"library",element:<CurrentLibrary/>},
 {path:"journey",element:<JourneyPage/>},
 {path:"companion",element:<CompanionPage/>},
 {path:"timeline",element:<Navigate to="/journey" replace/>},
 {path:"more",element:<CurrentMore/>},
 {path:"learn/*",element:<Navigate to="/network-plus" replace/>},
 {path:"practice/*",element:<Navigate to="/mastery" replace/>},
 {path:"labs/*",element:<Navigate to="/network-plus" replace/>},
 {path:"session",element:<Navigate to="/network-plus" replace/>},
 {path:"*",element:<Navigate to="/" replace/>},
]}],{basename:"/v2"});
