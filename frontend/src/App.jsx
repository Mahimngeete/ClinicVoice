import { Navigate, Route, Routes } from "react-router-dom";
import Landing from "./pages/Landing.jsx";
import Receptionist from "./pages/Receptionist.jsx";
import AdminLayout from "./pages/admin/AdminLayout.jsx";
import Login from "./pages/admin/Login.jsx";
import Overview from "./pages/admin/Overview.jsx";
import Appointments from "./pages/admin/Appointments.jsx";
import Doctors from "./pages/admin/Doctors.jsx";
import Conversations from "./pages/admin/Conversations.jsx";
import ConversationDetail from "./pages/admin/ConversationDetail.jsx";
import Performance from "./pages/admin/Performance.jsx";

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/receptionist" element={<Receptionist />} />
      <Route path="/admin/login" element={<Login />} />
      <Route path="/admin" element={<AdminLayout />}>
        <Route index element={<Overview />} />
        <Route path="appointments" element={<Appointments />} />
        <Route path="doctors" element={<Doctors />} />
        <Route path="conversations" element={<Conversations />} />
        <Route path="conversations/:id" element={<ConversationDetail />} />
        <Route path="performance" element={<Performance />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
