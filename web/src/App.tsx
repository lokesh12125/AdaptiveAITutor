import { Compass, Loader2 } from "lucide-react";
import { lazy, Suspense, type ReactNode } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { AppShell } from "./components/layout/AppShell";
import { ErrorBoundary } from "./components/layout/ErrorBoundary";
import { EmptyState, LinkButton, PageSkeleton } from "./components/ui/primitives";
import { homeFor, isTeacher, useAuth } from "./lib/auth";
import { useDocumentTitle } from "./lib/hooks";
import Landing from "./pages/public/Landing";
import Login from "./pages/public/Login";
import NotFound from "./pages/public/NotFound";

// Workspace pages load on demand: students never download the teacher screens.
const Account = lazy(() => import("./pages/shared/Account"));
const StudentDashboard = lazy(() => import("./pages/student/Dashboard"));
const StudentAssignments = lazy(() => import("./pages/student/Assignments"));
const StudentAssignmentDetail = lazy(() => import("./pages/student/AssignmentDetail"));
const AnswerQuestion = lazy(() => import("./pages/student/AnswerQuestion"));
const AttemptResult = lazy(() => import("./pages/student/AttemptResult"));
const Practice = lazy(() => import("./pages/student/Practice"));
const History = lazy(() => import("./pages/student/History"));
const Progress = lazy(() => import("./pages/student/Progress"));
const Overview = lazy(() => import("./pages/teacher/Overview"));
const QuestionBank = lazy(() => import("./pages/teacher/QuestionBank"));
const QuestionEditor = lazy(() => import("./pages/teacher/QuestionEditor"));
const TeacherAssignments = lazy(() => import("./pages/teacher/Assignments"));
const AssignmentEditor = lazy(() => import("./pages/teacher/AssignmentEditor"));
const TeacherAssignmentDetail = lazy(() => import("./pages/teacher/AssignmentDetail"));
const AttemptReview = lazy(() => import("./pages/teacher/AttemptReview"));
const ReviewQueue = lazy(() => import("./pages/teacher/ReviewQueue"));
const Playground = lazy(() => import("./pages/teacher/Playground"));
const Exams = lazy(() => import("./pages/teacher/Exams"));
const ExamDetail = lazy(() => import("./pages/teacher/ExamDetail"));
const ReferenceDocuments = lazy(() => import("./pages/teacher/ReferenceDocuments"));

function FullPageLoader() {
  return (
    <div className="grid min-h-dvh place-items-center bg-canvas" role="status">
      <Loader2 className="size-6 animate-spin text-brand" aria-label="Loading" />
    </div>
  );
}

/** Signed-in users only; each workspace is limited to its roles. */
function RequireArea({ area, children }: { area: "app" | "teach"; children: ReactNode }) {
  const { user, ready } = useAuth();
  const location = useLocation();
  if (!ready) return <FullPageLoader />;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  const teacher = isTeacher(user);
  if (area === "teach" && !teacher) return <Navigate to="/app" replace />;
  if (area === "app" && teacher) return <Navigate to="/teach" replace />;
  return <>{children}</>;
}

function PublicOnly({ children }: { children: ReactNode }) {
  const { user, ready } = useAuth();
  if (!ready) return <FullPageLoader />;
  if (user) return <Navigate to={homeFor(user)} replace />;
  return <>{children}</>;
}

function InAppNotFound({ home }: { home: string }) {
  useDocumentTitle("Page not found");
  return (
    <EmptyState icon={<Compass className="size-5" />} title="Page not found" action={<LinkButton to={home}>Back to the dashboard</LinkButton>}>
      This page does not exist or has moved.
    </EmptyState>
  );
}

const page = (element: ReactNode) => <Suspense fallback={<PageSkeleton />}>{element}</Suspense>;

export default function App() {
  return (
    <ErrorBoundary>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/login" element={<PublicOnly><Login mode="login" /></PublicOnly>} />
        <Route path="/signup" element={<PublicOnly><Login mode="signup" /></PublicOnly>} />

        <Route path="/app" element={<RequireArea area="app"><AppShell area="app" /></RequireArea>}>
          <Route index element={page(<StudentDashboard />)} />
          <Route path="assignments" element={page(<StudentAssignments />)} />
          <Route path="assignments/:assignmentId" element={page(<StudentAssignmentDetail />)} />
          <Route path="assignments/:assignmentId/questions/:questionId" element={page(<AnswerQuestion />)} />
          <Route path="practice" element={page(<Practice />)} />
          <Route path="practice/:questionId" element={page(<AnswerQuestion />)} />
          <Route path="history" element={page(<History />)} />
          <Route path="attempts/:attemptId" element={page(<AttemptResult />)} />
          <Route path="progress" element={page(<Progress />)} />
          <Route path="account" element={page(<Account />)} />
          <Route path="*" element={<InAppNotFound home="/app" />} />
        </Route>

        <Route path="/teach" element={<RequireArea area="teach"><AppShell area="teach" /></RequireArea>}>
          <Route index element={page(<Overview />)} />
          <Route path="questions" element={page(<QuestionBank />)} />
          <Route path="questions/new" element={page(<QuestionEditor />)} />
          <Route path="questions/:questionId" element={page(<QuestionEditor />)} />
          <Route path="assignments" element={page(<TeacherAssignments />)} />
          <Route path="assignments/new" element={page(<AssignmentEditor />)} />
          <Route path="assignments/:assignmentId" element={page(<TeacherAssignmentDetail />)} />
          <Route path="assignments/:assignmentId/edit" element={page(<AssignmentEditor />)} />
          <Route path="attempts/:attemptId" element={page(<AttemptReview />)} />
          <Route path="review" element={page(<ReviewQueue />)} />
          <Route path="playground" element={page(<Playground />)} />
          <Route path="exams" element={page(<Exams />)} />
          <Route path="exams/:examId" element={page(<ExamDetail />)} />
          <Route path="documents" element={page(<ReferenceDocuments />)} />
          <Route path="account" element={page(<Account />)} />
          <Route path="*" element={<InAppNotFound home="/teach" />} />
        </Route>

        <Route path="*" element={<NotFound />} />
      </Routes>
    </ErrorBoundary>
  );
}
