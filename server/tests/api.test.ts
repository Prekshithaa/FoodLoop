import { beforeAll, describe, expect, it, vi } from 'vitest';
import request from 'supertest';

let app: typeof import('../src/app').app;
let authorizeRole: typeof import('../src/middleware/auth').authorizeRole;
beforeAll(async () => {
  process.env.JWT_SECRET = 'test-only-secret-with-at-least-32-characters';
  process.env.DATABASE_URL = 'postgresql://unused:unused@127.0.0.1:5432/unused';
  ({ app } = await import('../src/app'));
  ({ authorizeRole } = await import('../src/middleware/auth'));
});

describe('FoodLoop API routes', () => {
  it('exposes a liveness endpoint', async () => {
    const response = await request(app).get('/health');
    expect(response.status).toBe(200);
    expect(response.body).toMatchObject({ success: true, status: 'healthy' });
  });

  it('protects provider endpoints', async () => {
    const response = await request(app).get('/api/waste');
    expect(response.status).toBe(401);
    expect(response.body.success).toBe(false);
  });

  it('allows only the matching role through role middleware', () => {
    const nextStudent = vi.fn();
    authorizeRole('STUDENT' as any)({ user: { role: 'STUDENT' } } as any, {} as any, nextStudent);
    expect(nextStudent).toHaveBeenCalledOnce();
    expect(nextStudent).toHaveBeenCalledWith();

    const nextProvider = vi.fn();
    authorizeRole('FOOD_PROVIDER' as any)({ user: { role: 'STUDENT' } } as any, {} as any, nextProvider);
    expect(nextProvider).toHaveBeenCalledOnce();
    expect(nextProvider.mock.calls[0][0].statusCode).toBe(403);
  });

  it('validates login input before accessing the database', async () => {
    const response = await request(app).post('/api/auth/login').send({ email: 'bad', password: '' });
    expect(response.status).toBe(400);
    expect(response.body.message).toBe('Validation failed');
  });

  it('returns consistent not found responses', async () => {
    const response = await request(app).get('/api/not-a-route');
    expect(response.status).toBe(404);
    expect(response.body).toMatchObject({ success: false, message: 'Route not found.' });
  });
});
