import { RequestStatus, SurplusStatus } from '@prisma/client';
import { prisma } from '../config/db';
import { AppError } from '../middleware/error';
import { createNotification } from './notificationService';

export async function createSurplusListing(
  providerProfileId: string,
  data: {
    foodName: string;
    category: string;
    quantityAvailable: number;
    unit: string;
    preparationTime: string;
    collectionDeadline: string;
    pickupAddress: string;
    storageInstructions?: string | null;
    safetyConfirmed: boolean;
  }
) {
  if (!data.safetyConfirmed) {
    throw new AppError('Food safety check must be confirmed prior to listing surplus food.', 400);
  }

  const quantity = Number(data.quantityAvailable);

  return await prisma.surplusFood.create({
    data: {
      providerId: providerProfileId,
      foodName: data.foodName.trim(),
      category: data.category.trim(),
      quantityAvailable: quantity,
      totalQuantity: quantity,
      unit: data.unit.trim(),
      preparationTime: data.preparationTime.trim(),
      collectionDeadline: data.collectionDeadline.trim(),
      pickupAddress: data.pickupAddress.trim(),
      storageInstructions: data.storageInstructions ? data.storageInstructions.trim() : null,
      safetyConfirmed: true,
      status: SurplusStatus.AVAILABLE,
    },
  });
}

export async function getSurplusListings(filters?: {
  category?: string;
  search?: string;
  onlyAvailable?: boolean;
}) {
  const where: any = {};

  if (filters?.onlyAvailable !== false) {
    where.status = {
      in: [SurplusStatus.AVAILABLE, SurplusStatus.PARTIALLY_RESERVED],
    };
    where.quantityAvailable = { gt: 0 };
  }

  if (filters?.category && filters.category !== 'All') {
    where.category = { equals: filters.category, mode: 'insensitive' };
  }

  if (filters?.search) {
    where.OR = [
      { foodName: { contains: filters.search, mode: 'insensitive' } },
      { pickupAddress: { contains: filters.search, mode: 'insensitive' } },
      { category: { contains: filters.search, mode: 'insensitive' } },
    ];
  }

  const listings = await prisma.surplusFood.findMany({
    where,
    include: {
      provider: {
        select: {
          id: true,
          organizationName: true,
          organizationType: true,
          address: true,
          contactNumber: true,
        },
      },
      _count: {
        select: { foodRequests: true },
      },
    },
    orderBy: { createdAt: 'desc' },
  });

  return listings.map((l) => ({
    ...l,
    quantityAvailable: Number(l.quantityAvailable),
    totalQuantity: Number(l.totalQuantity),
  }));
}

export async function getProviderListings(providerProfileId: string) {
  const listings = await prisma.surplusFood.findMany({
    where: { providerId: providerProfileId },
    include: {
      foodRequests: {
        include: {
          recipient: {
            select: {
              id: true,
              organizationName: true,
              organizationType: true,
              address: true,
              contactNumber: true,
              user: { select: { email: true } },
            },
          },
          pickupRecord: true,
        },
        orderBy: { createdAt: 'desc' },
      },
    },
    orderBy: { createdAt: 'desc' },
  });

  return listings.map((l) => ({
    ...l,
    quantityAvailable: Number(l.quantityAvailable),
    totalQuantity: Number(l.totalQuantity),
    foodRequests: l.foodRequests.map((r) => ({
      ...r,
      requestedQuantity: Number(r.requestedQuantity),
    })),
  }));
}

export async function createFoodRequest(
  recipientProfileId: string,
  data: {
    surplusFoodId: string;
    requestedQuantity: number;
    message?: string | null;
  }
) {
  const listing = await prisma.surplusFood.findUnique({
    where: { id: data.surplusFoodId },
    include: { provider: { include: { user: true } } },
  });

  if (!listing) {
    throw new AppError('Food listing not found.', 404);
  }

  if (listing.status === SurplusStatus.FULLY_RESERVED || listing.status === SurplusStatus.COMPLETED) {
    throw new AppError('This food listing is no longer available.', 400);
  }

  const availableQty = Number(listing.quantityAvailable);
  const requestedQty = Number(data.requestedQuantity);

  if (requestedQty > availableQty) {
    throw new AppError(
      `Requested quantity (${requestedQty} ${listing.unit}) exceeds currently available quantity (${availableQty} ${listing.unit}).`,
      400
    );
  }

  const recipient = await prisma.recipientProfile.findUnique({
    where: { id: recipientProfileId },
  });

  const request = await prisma.foodRequest.create({
    data: {
      surplusFoodId: data.surplusFoodId,
      recipientId: recipientProfileId,
      requestedQuantity: requestedQty,
      message: data.message ? data.message.trim() : null,
      status: RequestStatus.PENDING,
    },
    include: {
      surplusFood: true,
    },
  });

  // Notify provider
  await createNotification({
    userId: listing.provider.userId,
    title: 'New Food Pickup Request',
    message: `${recipient?.organizationName || 'A recipient organization'} requested ${requestedQty} ${listing.unit} of "${listing.foodName}".`,
    link: '/provider/surplus',
  });

  return {
    ...request,
    requestedQuantity: Number(request.requestedQuantity),
  };
}

export async function updateFoodRequestStatus(
  providerProfileId: string,
  requestId: string,
  data: {
    status: RequestStatus;
    rejectionReason?: string | null;
  }
) {
  return await prisma.$transaction(async (tx) => {
    const request = await tx.foodRequest.findUnique({
      where: { id: requestId },
      include: {
        surplusFood: { include: { provider: true } },
        recipient: { include: { user: true } },
      },
    });

    if (!request) {
      throw new AppError('Food request not found.', 404);
    }

    if (request.surplusFood.providerId !== providerProfileId) {
      throw new AppError('Unauthorized: You do not own this surplus listing.', 403);
    }

    const requestedQty = Number(request.requestedQuantity);
    const availableQty = Number(request.surplusFood.quantityAvailable);

    if (data.status === RequestStatus.ACCEPTED) {
      if (request.status !== RequestStatus.PENDING) {
        throw new AppError('Only pending requests can be accepted.', 400);
      }

      if (requestedQty > availableQty) {
        throw new AppError(
          `Cannot accept request: Requested quantity (${requestedQty}) exceeds remaining surplus quantity (${availableQty}).`,
          400
        );
      }

      // Reserve quantity
      const newAvailable = Number((availableQty - requestedQty).toFixed(2));
      const newListingStatus = newAvailable <= 0 ? SurplusStatus.FULLY_RESERVED : SurplusStatus.PARTIALLY_RESERVED;

      const reservation = await tx.surplusFood.updateMany({
        where: {
          id: request.surplusFoodId,
          quantityAvailable: request.surplusFood.quantityAvailable,
          status: { in: [SurplusStatus.AVAILABLE, SurplusStatus.PARTIALLY_RESERVED] },
        },
        data: {
          quantityAvailable: newAvailable,
          status: newListingStatus,
        },
      });
      if (reservation.count !== 1) {
        throw new AppError('Available quantity changed while reviewing this request. Refresh and try again.', 409);
      }

      const updatedRequest = await tx.foodRequest.update({
        where: { id: requestId },
        data: { status: RequestStatus.ACCEPTED },
      });

      await createNotification({
        userId: request.recipient.userId,
        title: 'Food Request Accepted!',
        message: `Your request for ${requestedQty} ${request.surplusFood.unit} of "${request.surplusFood.foodName}" was accepted by ${request.surplusFood.provider.organizationName}. Pickup deadline: ${request.surplusFood.collectionDeadline}.`,
        link: '/recipient/requests',
      });

      return updatedRequest;
    }

    if (data.status === RequestStatus.REJECTED) {
      if (request.status !== RequestStatus.PENDING) {
        throw new AppError('Only pending requests can be rejected.', 400);
      }
      const updatedRequest = await tx.foodRequest.update({
        where: { id: requestId },
        data: {
          status: RequestStatus.REJECTED,
          rejectionReason: data.rejectionReason ? data.rejectionReason.trim() : 'Requested quantity or timing unavailable.',
        },
      });

      await createNotification({
        userId: request.recipient.userId,
        title: 'Food Request Not Accepted',
        message: `Your request for "${request.surplusFood.foodName}" was declined: ${data.rejectionReason || 'Quantity not available.'}`,
        link: '/recipient/requests',
      });

      return updatedRequest;
    }

    if (data.status === RequestStatus.COLLECTED) {
      if (request.status !== RequestStatus.ACCEPTED) {
        throw new AppError('Only an accepted request can be marked collected.', 400);
      }
      // Mark as collected and record pickup
      const updatedRequest = await tx.foodRequest.update({
        where: { id: requestId },
        data: { status: RequestStatus.COLLECTED },
      });

      await tx.pickupRecord.upsert({
        where: { foodRequestId: requestId },
        create: {
          foodRequestId: requestId,
          providerId: providerProfileId,
          recipientId: request.recipientId,
          collectedQuantity: requestedQty,
          collectedAt: new Date(),
          verificationNotes: 'Verified and collected at provider location.',
        },
        update: {
          collectedAt: new Date(),
        },
      });

      // If all surplus has been claimed and collected, mark listing complete
      const listing = await tx.surplusFood.findUnique({
        where: { id: request.surplusFoodId },
      });

      if (listing && Number(listing.quantityAvailable) <= 0) {
        await tx.surplusFood.update({
          where: { id: request.surplusFoodId },
          data: { status: SurplusStatus.COMPLETED },
        });
      }

      await createNotification({
        userId: request.recipient.userId,
        title: 'Food Pickup Completed',
        message: `Successful pickup recorded for ${requestedQty} ${request.surplusFood.unit} of "${request.surplusFood.foodName}". Thank you for reducing food waste!`,
        link: '/recipient/requests',
      });

      return updatedRequest;
    }

    if (request.status !== RequestStatus.PENDING) {
      throw new AppError('Only pending requests can be cancelled.', 400);
    }

    const updated = await tx.foodRequest.update({
      where: { id: requestId },
      data: { status: data.status },
    });

    return updated;
  });
}

export async function getRecipientRequests(recipientProfileId: string) {
  const requests = await prisma.foodRequest.findMany({
    where: { recipientId: recipientProfileId },
    include: {
      surplusFood: {
        include: {
          provider: {
            select: {
              organizationName: true,
              organizationType: true,
              address: true,
              contactNumber: true,
            },
          },
        },
      },
      pickupRecord: true,
    },
    orderBy: { createdAt: 'desc' },
  });

  return requests.map((r) => ({
    ...r,
    requestedQuantity: Number(r.requestedQuantity),
    surplusFood: {
      ...r.surplusFood,
      quantityAvailable: Number(r.surplusFood.quantityAvailable),
      totalQuantity: Number(r.surplusFood.totalQuantity),
    },
  }));
}
