import { Router } from 'express';
import { Role } from '@prisma/client';
import {
  handleGetMealPlanRecommendation,
  handlePredictDemandML,
  handleTrainMLModel,
  handleGetMLModelInfo,
} from '../controllers/planningController';
import { authenticateToken, authorizeRole } from '../middleware/auth';
import { validateRequest } from '../middleware/validate';
import { smartPlanningSchema } from '../validators';
import { z } from 'zod';

const router = Router();
router.use(authenticateToken, authorizeRole(Role.FOOD_PROVIDER));
router.post('/recommendation', validateRequest(smartPlanningSchema), handleGetMealPlanRecommendation);
router.post('/predict-demand', validateRequest(smartPlanningSchema.extend({ dayOfWeek: z.number().int().min(0).max(6).optional(), dishName: z.string().max(200).optional() })), handlePredictDemandML);
router.get('/model-info', handleGetMLModelInfo);
router.post('/train', handleTrainMLModel);
export default router;
