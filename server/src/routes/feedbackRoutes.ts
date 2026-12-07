import { Router } from 'express';
import { Role } from '@prisma/client';
import {
  handleSubmitFeedback,
  handleGetProviderFeedback,
  handleGetStudentFeedbackHistory,
  handleGetStudentImpact,
  handleGetAllProviders,
} from '../controllers/feedbackController';
import { authenticateToken, authorizeRole } from '../middleware/auth';
import { validateRequest } from '../middleware/validate';
import { mealFeedbackSchema } from '../validators';

const router = Router();

router.use(authenticateToken);

// Student submits feedback
router.post(
  '/',
  authorizeRole(Role.STUDENT),
  validateRequest(mealFeedbackSchema),
  handleSubmitFeedback
);

// Provider reviews feedback received
router.get(
  '/provider',
  authorizeRole(Role.FOOD_PROVIDER),
  handleGetProviderFeedback
);

// Student views their own feedback history
router.get(
  '/student/history',
  authorizeRole(Role.STUDENT),
  handleGetStudentFeedbackHistory
);

// Student views their personal food waste reduction impact
router.get(
  '/student/impact',
  authorizeRole(Role.STUDENT),
  handleGetStudentImpact
);

// Get list of providers for dropdown selector
router.get('/providers', handleGetAllProviders);

export default router;
