import { Router } from 'express';
import { Role } from '@prisma/client';
import {
  handleCreateSurplusListing,
  handleGetSurplusListings,
  handleGetProviderListings,
  handleCreateFoodRequest,
  handleUpdateFoodRequestStatus,
  handleGetRecipientRequests,
} from '../controllers/surplusController';
import { authenticateToken, authorizeRole } from '../middleware/auth';
import { validateRequest } from '../middleware/validate';
import { foodRequestSchema, surplusFoodSchema, updateRequestStatusSchema } from '../validators';

const router = Router();
router.get('/available', authenticateToken, authorizeRole(Role.RECIPIENT_ORGANIZATION), handleGetSurplusListings);
router.post('/', authenticateToken, authorizeRole(Role.FOOD_PROVIDER), validateRequest(surplusFoodSchema), handleCreateSurplusListing);
router.get('/provider', authenticateToken, authorizeRole(Role.FOOD_PROVIDER), handleGetProviderListings);
router.post('/requests', authenticateToken, authorizeRole(Role.RECIPIENT_ORGANIZATION), validateRequest(foodRequestSchema), handleCreateFoodRequest);
router.get('/requests/mine', authenticateToken, authorizeRole(Role.RECIPIENT_ORGANIZATION), handleGetRecipientRequests);
router.patch('/requests/:id', authenticateToken, authorizeRole(Role.FOOD_PROVIDER), validateRequest(updateRequestStatusSchema), handleUpdateFoodRequestStatus);
export default router;
