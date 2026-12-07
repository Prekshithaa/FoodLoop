import { Router } from 'express';
import { Role } from '@prisma/client';
import { handleGetProviderAnalytics } from '../controllers/analyticsController';
import { authenticateToken, authorizeRole } from '../middleware/auth';

const router = Router();
router.get('/provider', authenticateToken, authorizeRole(Role.FOOD_PROVIDER), handleGetProviderAnalytics);
export default router;
