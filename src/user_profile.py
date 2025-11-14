from bson.objectid import ObjectId
from aitut_api.db import collection

# Test auto-deploy v1

class UserProfileDB:
    def __init__(self):
        self.collection = collection

    def create_user(self, user_data):
        """
        user_data should be a dictionary like:
        {
          "userId": "string",
          "email": "string",
          "joinDate": "datetime",
          "preferredLanguage": "string",
          "role": ["student", "mentor"],
          "profile": {
            "name": "string",
            "lastActive": "datetime"
          }
        }
        """
        result = self.collection.insert_one(user_data)
        return str(result.inserted_id)

    def get_user_by_id(self, user_id):
        return self.collection.find_one({"userId": user_id})

    def get_all_users(self):
        return list(self.collection.find())

    def update_user(self, user_id, updated_fields):
        """
        Updates fields of a user with a matching userId
        """
        result = self.collection.update_one(
            {"userId": user_id},
            {"$set": updated_fields}
        )
        return result.modified_count

    def delete_user(self, user_id):
        result = self.collection.delete_one({"userId": user_id})
        return result.deleted_count