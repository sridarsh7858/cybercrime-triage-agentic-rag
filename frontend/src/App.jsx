import { Routes, Route, Navigate } from "react-router-dom";
import Login from "./pages/Login";
import VictimDashboard from "./pages/VictimDashboard";
import CyberDashboard from "./pages/CyberDashboard";
import ProtectedRoute from "./components/ProtectedRoute";

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      {/* Complainant side: file an incident, act on the mitigation steps, ask
          about any of them. */}
      <Route
        path="/"
        element={
          <ProtectedRoute>
            <VictimDashboard />
          </ProtectedRoute>
        }
      />
      {/* Cyber-cell side: the full outlook on every case plus the query inbox. */}
      <Route
        path="/cyber"
        element={
          <ProtectedRoute>
            <CyberDashboard />
          </ProtectedRoute>
        }
      />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
