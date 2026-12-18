import { Navigate, NavLink, Outlet, Route, Routes, useNavigate } from 'react-router-dom';
import { useAuth } from './auth/AuthProvider';
import { LoginPage } from './features/auth/LoginPage';
import { CameraListPage } from './features/cameras/CameraListPage';
import { LineEditorPage } from './features/lines/LineEditorPage';
import { EventLogPage } from './features/events/EventLogPage';
import { StatsPage } from './features/dashboard/StatsPage';
import { ModelVersionsPage } from './features/models/ModelVersionsPage';

function ProtectedLayout() {
  const { user, loading, logout } = useAuth();
  const navigate = useNavigate();
  if (loading) return <main className="center-state">Проверка сессии…</main>;
  if (!user) return <Navigate to="/login" replace />;

  return (
    <div className="app-shell">
      <header className="topbar">
        <NavLink className="brand" to="/cameras">Line Crossing</NavLink>
        <nav className="main-nav" aria-label="Основная навигация">
          <NavLink to="/cameras">Камеры</NavLink>
          <NavLink to="/events">События</NavLink>
          <NavLink to="/stats">Статистика</NavLink>
          <NavLink to="/models">Модели</NavLink>
        </nav>
        <div className="user-menu">
          <span>{user.username} · {user.role}</span>
          <button className="button button-quiet" onClick={() => { logout(); navigate('/login'); }}>
            Выйти
          </button>
        </div>
      </header>
      <main className="page-content"><Outlet /></main>
    </div>
  );
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<ProtectedLayout />}>
        <Route index element={<Navigate to="/cameras" replace />} />
        <Route path="/cameras" element={<CameraListPage />} />
        <Route path="/cameras/:cameraId/lines" element={<LineEditorPage />} />
        <Route path="/events" element={<EventLogPage />} />
        <Route path="/stats" element={<StatsPage />} />
        <Route path="/models" element={<ModelVersionsPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/cameras" replace />} />
    </Routes>
  );
}
