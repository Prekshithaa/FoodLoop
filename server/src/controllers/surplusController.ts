import { Request, Response, NextFunction } from 'express';
import {
  createSurplusListing,
  getSurplusListings,
  getProviderListings,
  createFoodRequest,
  updateFoodRequestStatus,
  getRecipientRequests,
} from '../services/surplusService';

export async function handleCreateSurplusListing(req: Request, res: Response, next: NextFunction) {
  try {
    const providerProfileId = req.user!.profileId;
    const listing = await createSurplusListing(providerProfileId, req.body);
    return res.status(201).json({
      success: true,
      message: 'Surplus food listing published successfully',
      data: listing,
    });
  } catch (error) {
    next(error);
  }
}

export async function handleGetSurplusListings(req: Request, res: Response, next: NextFunction) {
  try {
    const { category, search } = req.query;
    const listings = await getSurplusListings({
      category: category as string,
      search: search as string,
    });
    return res.status(200).json({
      success: true,
      data: listings,
    });
  } catch (error) {
    next(error);
  }
}

export async function handleGetProviderListings(req: Request, res: Response, next: NextFunction) {
  try {
    const providerProfileId = req.user!.profileId;
    const listings = await getProviderListings(providerProfileId);
    return res.status(200).json({
      success: true,
      data: listings,
    });
  } catch (error) {
    next(error);
  }
}

export async function handleCreateFoodRequest(req: Request, res: Response, next: NextFunction) {
  try {
    const recipientProfileId = req.user!.profileId;
    const request = await createFoodRequest(recipientProfileId, req.body);
    return res.status(201).json({
      success: true,
      message: 'Food pickup request submitted to provider',
      data: request,
    });
  } catch (error) {
    next(error);
  }
}

export async function handleUpdateFoodRequestStatus(req: Request, res: Response, next: NextFunction) {
  try {
    const providerProfileId = req.user!.profileId;
    const requestId = req.params.id;
    const updated = await updateFoodRequestStatus(providerProfileId, requestId, req.body);
    return res.status(200).json({
      success: true,
      message: `Request status updated to ${req.body.status}`,
      data: updated,
    });
  } catch (error) {
    next(error);
  }
}

export async function handleGetRecipientRequests(req: Request, res: Response, next: NextFunction) {
  try {
    const recipientProfileId = req.user!.profileId;
    const requests = await getRecipientRequests(recipientProfileId);
    return res.status(200).json({
      success: true,
      data: requests,
    });
  } catch (error) {
    next(error);
  }
}
