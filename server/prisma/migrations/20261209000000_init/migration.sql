-- CreateEnum
CREATE TYPE "Role" AS ENUM ('STUDENT', 'FOOD_PROVIDER', 'RECIPIENT_ORGANIZATION');

-- CreateEnum
CREATE TYPE "MealType" AS ENUM ('BREAKFAST', 'LUNCH', 'SNACKS', 'DINNER');

-- CreateEnum
CREATE TYPE "PortionSize" AS ENUM ('TOO_LITTLE', 'JUST_RIGHT', 'TOO_MUCH');

-- CreateEnum
CREATE TYPE "WasteObservation" AS ENUM ('NONE', 'LITTLE', 'A_LOT', 'NOT_SURE');

-- CreateEnum
CREATE TYPE "WasteType" AS ENUM ('PLATE_WASTE', 'UNSERVED_SURPLUS');

-- CreateEnum
CREATE TYPE "SurplusStatus" AS ENUM ('AVAILABLE', 'PARTIALLY_RESERVED', 'FULLY_RESERVED', 'COMPLETED', 'EXPIRED', 'CANCELLED');

-- CreateEnum
CREATE TYPE "RequestStatus" AS ENUM ('PENDING', 'ACCEPTED', 'REJECTED', 'CANCELLED', 'COLLECTED');

-- CreateEnum
CREATE TYPE "NotificationType" AS ENUM ('REQUEST_SUBMITTED', 'REQUEST_ACCEPTED', 'REQUEST_REJECTED', 'PICKUP_COMPLETED', 'DEADLINE_REMINDER', 'FEEDBACK_RECEIVED', 'SYSTEM_ALERT');

-- CreateTable
CREATE TABLE "User" (
    "id" TEXT NOT NULL,
    "email" TEXT NOT NULL,
    "passwordHash" TEXT NOT NULL,
    "role" "Role" NOT NULL,
    "isActive" BOOLEAN NOT NULL DEFAULT true,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updatedAt" TIMESTAMP(3) NOT NULL,

    CONSTRAINT "User_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "StudentProfile" (
    "id" TEXT NOT NULL,
    "userId" TEXT NOT NULL,
    "fullName" TEXT NOT NULL,
    "college" TEXT NOT NULL,
    "contactNumber" TEXT NOT NULL,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updatedAt" TIMESTAMP(3) NOT NULL,

    CONSTRAINT "StudentProfile_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "ProviderProfile" (
    "id" TEXT NOT NULL,
    "userId" TEXT NOT NULL,
    "organizationName" TEXT NOT NULL,
    "organizationType" TEXT NOT NULL,
    "address" TEXT NOT NULL,
    "contactNumber" TEXT NOT NULL,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updatedAt" TIMESTAMP(3) NOT NULL,

    CONSTRAINT "ProviderProfile_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "RecipientProfile" (
    "id" TEXT NOT NULL,
    "userId" TEXT NOT NULL,
    "organizationName" TEXT NOT NULL,
    "organizationType" TEXT NOT NULL,
    "address" TEXT NOT NULL,
    "contactNumber" TEXT NOT NULL,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updatedAt" TIMESTAMP(3) NOT NULL,

    CONSTRAINT "RecipientProfile_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "MealFeedback" (
    "id" TEXT NOT NULL,
    "studentId" TEXT NOT NULL,
    "providerId" TEXT NOT NULL,
    "mealType" "MealType" NOT NULL,
    "dishName" TEXT NOT NULL,
    "rating" INTEGER NOT NULL,
    "tasteRating" INTEGER NOT NULL DEFAULT 3,
    "portionSize" "PortionSize" NOT NULL,
    "hadLeftover" BOOLEAN NOT NULL DEFAULT false,
    "leftoverQuantityKg" DECIMAL(6,2),
    "wasteObservation" "WasteObservation" NOT NULL DEFAULT 'NONE',
    "suggestion" TEXT,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "MealFeedback_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "DailyMeal" (
    "id" TEXT NOT NULL,
    "providerId" TEXT NOT NULL,
    "mealDate" DATE NOT NULL,
    "mealType" "MealType" NOT NULL,
    "menu" TEXT NOT NULL,
    "expectedAttendance" INTEGER NOT NULL,
    "actualAttendance" INTEGER NOT NULL,
    "preparedKg" DECIMAL(8,2) NOT NULL,
    "plateWasteKg" DECIMAL(8,2) NOT NULL DEFAULT 0.0,
    "surplusKg" DECIMAL(8,2) NOT NULL DEFAULT 0.0,
    "consumedKg" DECIMAL(8,2) NOT NULL,
    "notes" TEXT,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updatedAt" TIMESTAMP(3) NOT NULL,

    CONSTRAINT "DailyMeal_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "WasteRecord" (
    "id" TEXT NOT NULL,
    "providerId" TEXT NOT NULL,
    "wasteType" "WasteType" NOT NULL,
    "mealType" "MealType" NOT NULL,
    "dishName" TEXT,
    "quantityKg" DECIMAL(8,2) NOT NULL,
    "recordDate" DATE NOT NULL,
    "notes" TEXT,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "WasteRecord_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "MealHistory" (
    "id" TEXT NOT NULL,
    "providerId" TEXT NOT NULL,
    "mealDate" DATE NOT NULL,
    "mealType" "MealType" NOT NULL,
    "menu" TEXT NOT NULL,
    "expectedAttendance" INTEGER NOT NULL,
    "actualAttendance" INTEGER NOT NULL,
    "preparedKg" DECIMAL(8,2) NOT NULL,
    "plateWasteKg" DECIMAL(8,2) NOT NULL DEFAULT 0.0,
    "surplusKg" DECIMAL(8,2) NOT NULL DEFAULT 0.0,
    "consumedKg" DECIMAL(8,2) NOT NULL,
    "studentFeedback" TEXT,
    "notes" TEXT,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "MealHistory_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "SurplusFood" (
    "id" TEXT NOT NULL,
    "providerId" TEXT NOT NULL,
    "foodName" TEXT NOT NULL,
    "category" TEXT NOT NULL,
    "quantityAvailable" DECIMAL(8,2) NOT NULL,
    "totalQuantity" DECIMAL(8,2) NOT NULL,
    "unit" TEXT NOT NULL DEFAULT 'kg',
    "preparationTime" TEXT NOT NULL,
    "collectionDeadline" TEXT NOT NULL,
    "pickupAddress" TEXT NOT NULL,
    "storageInstructions" TEXT,
    "safetyConfirmed" BOOLEAN NOT NULL DEFAULT false,
    "status" "SurplusStatus" NOT NULL DEFAULT 'AVAILABLE',
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updatedAt" TIMESTAMP(3) NOT NULL,

    CONSTRAINT "SurplusFood_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "FoodRequest" (
    "id" TEXT NOT NULL,
    "surplusFoodId" TEXT NOT NULL,
    "recipientId" TEXT NOT NULL,
    "requestedQuantity" DECIMAL(8,2) NOT NULL,
    "message" TEXT,
    "status" "RequestStatus" NOT NULL DEFAULT 'PENDING',
    "rejectionReason" TEXT,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updatedAt" TIMESTAMP(3) NOT NULL,

    CONSTRAINT "FoodRequest_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "PickupRecord" (
    "id" TEXT NOT NULL,
    "foodRequestId" TEXT NOT NULL,
    "providerId" TEXT NOT NULL,
    "recipientId" TEXT NOT NULL,
    "collectedQuantity" DECIMAL(8,2) NOT NULL,
    "collectedAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "verificationNotes" TEXT,
    "signatureOrOtp" TEXT,

    CONSTRAINT "PickupRecord_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "Notification" (
    "id" TEXT NOT NULL,
    "userId" TEXT NOT NULL,
    "title" TEXT NOT NULL,
    "message" TEXT NOT NULL,
    "type" "NotificationType" NOT NULL DEFAULT 'SYSTEM_ALERT',
    "isRead" BOOLEAN NOT NULL DEFAULT false,
    "link" TEXT,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "Notification_pkey" PRIMARY KEY ("id")
);

-- CreateIndex
CREATE UNIQUE INDEX "User_email_key" ON "User"("email");

-- CreateIndex
CREATE INDEX "User_email_idx" ON "User"("email");

-- CreateIndex
CREATE INDEX "User_role_idx" ON "User"("role");

-- CreateIndex
CREATE UNIQUE INDEX "StudentProfile_userId_key" ON "StudentProfile"("userId");

-- CreateIndex
CREATE UNIQUE INDEX "ProviderProfile_userId_key" ON "ProviderProfile"("userId");

-- CreateIndex
CREATE UNIQUE INDEX "RecipientProfile_userId_key" ON "RecipientProfile"("userId");

-- CreateIndex
CREATE INDEX "MealFeedback_studentId_idx" ON "MealFeedback"("studentId");

-- CreateIndex
CREATE INDEX "MealFeedback_providerId_idx" ON "MealFeedback"("providerId");

-- CreateIndex
CREATE INDEX "MealFeedback_mealType_idx" ON "MealFeedback"("mealType");

-- CreateIndex
CREATE INDEX "MealFeedback_createdAt_idx" ON "MealFeedback"("createdAt");

-- CreateIndex
CREATE INDEX "DailyMeal_providerId_idx" ON "DailyMeal"("providerId");

-- CreateIndex
CREATE INDEX "DailyMeal_mealDate_idx" ON "DailyMeal"("mealDate");

-- CreateIndex
CREATE INDEX "WasteRecord_providerId_idx" ON "WasteRecord"("providerId");

-- CreateIndex
CREATE INDEX "WasteRecord_recordDate_idx" ON "WasteRecord"("recordDate");

-- CreateIndex
CREATE INDEX "WasteRecord_wasteType_idx" ON "WasteRecord"("wasteType");

-- CreateIndex
CREATE INDEX "WasteRecord_mealType_idx" ON "WasteRecord"("mealType");

-- CreateIndex
CREATE INDEX "MealHistory_providerId_idx" ON "MealHistory"("providerId");

-- CreateIndex
CREATE INDEX "MealHistory_mealDate_idx" ON "MealHistory"("mealDate");

-- CreateIndex
CREATE INDEX "MealHistory_mealType_idx" ON "MealHistory"("mealType");

-- CreateIndex
CREATE INDEX "SurplusFood_providerId_idx" ON "SurplusFood"("providerId");

-- CreateIndex
CREATE INDEX "SurplusFood_status_idx" ON "SurplusFood"("status");

-- CreateIndex
CREATE INDEX "SurplusFood_category_idx" ON "SurplusFood"("category");

-- CreateIndex
CREATE INDEX "FoodRequest_surplusFoodId_idx" ON "FoodRequest"("surplusFoodId");

-- CreateIndex
CREATE INDEX "FoodRequest_recipientId_idx" ON "FoodRequest"("recipientId");

-- CreateIndex
CREATE INDEX "FoodRequest_status_idx" ON "FoodRequest"("status");

-- CreateIndex
CREATE UNIQUE INDEX "PickupRecord_foodRequestId_key" ON "PickupRecord"("foodRequestId");

-- CreateIndex
CREATE INDEX "PickupRecord_providerId_idx" ON "PickupRecord"("providerId");

-- CreateIndex
CREATE INDEX "PickupRecord_recipientId_idx" ON "PickupRecord"("recipientId");

-- CreateIndex
CREATE INDEX "Notification_userId_idx" ON "Notification"("userId");

-- CreateIndex
CREATE INDEX "Notification_isRead_idx" ON "Notification"("isRead");

-- AddForeignKey
ALTER TABLE "StudentProfile" ADD CONSTRAINT "StudentProfile_userId_fkey" FOREIGN KEY ("userId") REFERENCES "User"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "ProviderProfile" ADD CONSTRAINT "ProviderProfile_userId_fkey" FOREIGN KEY ("userId") REFERENCES "User"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "RecipientProfile" ADD CONSTRAINT "RecipientProfile_userId_fkey" FOREIGN KEY ("userId") REFERENCES "User"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "MealFeedback" ADD CONSTRAINT "MealFeedback_studentId_fkey" FOREIGN KEY ("studentId") REFERENCES "StudentProfile"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "MealFeedback" ADD CONSTRAINT "MealFeedback_providerId_fkey" FOREIGN KEY ("providerId") REFERENCES "ProviderProfile"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "DailyMeal" ADD CONSTRAINT "DailyMeal_providerId_fkey" FOREIGN KEY ("providerId") REFERENCES "ProviderProfile"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "WasteRecord" ADD CONSTRAINT "WasteRecord_providerId_fkey" FOREIGN KEY ("providerId") REFERENCES "ProviderProfile"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "MealHistory" ADD CONSTRAINT "MealHistory_providerId_fkey" FOREIGN KEY ("providerId") REFERENCES "ProviderProfile"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "SurplusFood" ADD CONSTRAINT "SurplusFood_providerId_fkey" FOREIGN KEY ("providerId") REFERENCES "ProviderProfile"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "FoodRequest" ADD CONSTRAINT "FoodRequest_surplusFoodId_fkey" FOREIGN KEY ("surplusFoodId") REFERENCES "SurplusFood"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "FoodRequest" ADD CONSTRAINT "FoodRequest_recipientId_fkey" FOREIGN KEY ("recipientId") REFERENCES "RecipientProfile"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "PickupRecord" ADD CONSTRAINT "PickupRecord_foodRequestId_fkey" FOREIGN KEY ("foodRequestId") REFERENCES "FoodRequest"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "PickupRecord" ADD CONSTRAINT "PickupRecord_providerId_fkey" FOREIGN KEY ("providerId") REFERENCES "ProviderProfile"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "PickupRecord" ADD CONSTRAINT "PickupRecord_recipientId_fkey" FOREIGN KEY ("recipientId") REFERENCES "RecipientProfile"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "Notification" ADD CONSTRAINT "Notification_userId_fkey" FOREIGN KEY ("userId") REFERENCES "User"("id") ON DELETE CASCADE ON UPDATE CASCADE;
