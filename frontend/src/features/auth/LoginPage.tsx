import { useState } from 'react';
import type { FormEvent } from 'react';
import { Navigate, useLocation, useNavigate } from 'react-router-dom';
import { ApiError } from '../../api/client';
import { useAuth } from '../../auth/AuthProvider';

export function LoginPage() {
  const { user, login, loading } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  if (loading) return <main className="center-state">Проверка сессии…</main>;
  if (user) return <Navigate to="/cameras" replace />;

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(username.trim(), password);
      const target = (location.state as { from?: string } | null)?.from ?? '/cameras';
      navigate(target, { replace: true });
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : 'Не удалось войти. Проверьте подключение к серверу.');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="login-page">
      <form className="login-card" onSubmit={handleSubmit}>
        <div className="eyebrow">Система мониторинга</div>
        <h1>Вход в систему</h1>
        <p className="muted">Используйте учётную запись оператора или администратора.</p>
        <label className="field-label" htmlFor="username">Имя пользователя</label>
        <input id="username" autoComplete="username" value={username} onChange={(event) => setUsername(event.target.value)} required />
        <label className="field-label" htmlFor="password">Пароль</label>
        <input id="password" type="password" autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} required />
        {error && <p className="error-message" role="alert">{error}</p>}
        <button className="button button-primary button-wide" disabled={submitting || !username.trim() || !password}>
          {submitting ? 'Вход…' : 'Войти'}
        </button>
      </form>
    </main>
  );
}
