import { Router } from 'express';
import { Role } from '@prisma/client';
import {
  handleCreateMealHistory,
  handleGetMealHistory,
} from '../controllers/mealHistoryController';
import { authenticateToken, authorizeRole } from '../middleware/auth';
import { validateRequest } from '../middleware/validate';
import { dailyMealSchema } from '../validators';

const router = Router();

router.use(authenticateToken);
router.use(authorizeRole(Role.FOOD_PROVIDER));

// Record daily meal preparation, attendance, and waste
router.post('/', validateRequest(dailyMealSchema), handleCreateMealHistory);

// Query historical meal preparation records
router.get('/', handleGetMealHistory);

export default router;
