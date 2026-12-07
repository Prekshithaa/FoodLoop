import { Router } from 'express';
import {
  handleRegisterStudent,
  handleRegisterProvider,
  handleRegisterRecipient,
  handleLogin,
  handleLogout,
  handleGetMe,
} from '../controllers/authController';
import { validateRequest } from '../middleware/validate';
import {
  registerStudentSchema,
  registerProviderSchema,
  registerRecipientSchema,
  loginSchema,
} from '../validators';
import { authenticateToken } from '../middleware/auth';
import { authLimiter } from '../middleware/rateLimiter';

const router = Router();

router.post('/register/student', authLimiter, validateRequest(registerStudentSchema), handleRegisterStudent);
router.post('/register/provider', authLimiter, validateRequest(registerProviderSchema), handleRegisterProvider);
router.post('/register/recipient', authLimiter, validateRequest(registerRecipientSchema), handleRegisterRecipient);
router.post('/login', authLimiter, validateRequest(loginSchema), handleLogin);
router.post('/logout', handleLogout);
router.get('/me', authenticateToken, handleGetMe);

export default router;
